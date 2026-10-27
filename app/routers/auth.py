"""Compte du médecin : inscription, connexion (verrouillage après des échecs), double
authentification, session (renouvellement, déconnexion), mot de passe (changement, oubli par lien), profil, réglages,
photo, signature, clé de l'audio gardé sur le poste, préférences de rédaction et son journal des accès."""

import base64
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit, emails, fermeture, photos, signatures, totp
from app.config import get_settings
from app.database import en_utc, get_db
from app.i18n import ErreurApi, t
from app.models import AuditLog, Doctor
from app.schemas import (
    AuditOut,
    CleAudioOut,
    DoctorOut,
    FermetureIn,
    PasswordChangeIn,
    PasswordForgotIn,
    PasswordResetIn,
    PhotoOut,
    PreferencesIO,
    ProfilIn,
    RecoveryCodesOut,
    RegisterIn,
    ReglagesIn,
    SignatureOut,
    TokenOut,
    TotpCodeIn,
    TotpDisableIn,
    TotpSetupOut,
)
from app.security import (
    connexion_du_jeton,
    create_token,
    current_doctor,
    empreinte_jeton,
    hash_password,
    login_limiter,
    oauth2_scheme,
    revoquer_sessions,
    verify_password,
)

router = APIRouter(prefix="/api", tags=["auth"])

_DUMMY_HASH = hash_password("dummy-password-for-timing")


@router.post("/auth/register", status_code=201, response_model=DoctorOut, dependencies=[Depends(login_limiter)])
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if not get_settings().allow_registration:
        raise ErreurApi(403, "serveur.inscriptions_fermees")
    email = body.email.lower()
    if db.scalar(select(Doctor).where(Doctor.email == email)):
        raise ErreurApi(409, "serveur.compte_existe")
    doctor = Doctor(email=email, password_hash=hash_password(body.password),
                    langue=body.langue or "he",
                    **body.model_dump(include=set(ProfilIn.model_fields)))  # Israël, son heure (13.5b)
    db.add(doctor)
    try:
        db.flush()
        audit.log(db, doctor.id, "register", "auth", doctor.id)
        db.commit()
    except IntegrityError:  # deux inscriptions simultanées avec le même e-mail : la contrainte UNIQUE tranche
        db.rollback()
        raise ErreurApi(409, "serveur.compte_existe") from None
    return doctor


# Même message dans tous les cas d'échec : un attaquant ne doit pas pouvoir deviner quels e-mails ont un compte,
# ni lesquels sont verrouillés.
# Clés des messages de connexion (textes dans static/langues/*.json) ; CODE_REQUIS est reconnu par l'interface.
ECHEC_CONNEXION = "serveur.echec_connexion"
# Le front affiche le champ « code » quand il reçoit exactement ce message (mot de passe correct, 2FA activée).
CODE_REQUIS = "serveur.code_requis"
CODE_INVALIDE = "serveur.code_invalide"


def _verrouille(doctor: Doctor, maintenant: datetime) -> bool:
    if doctor.locked_until is None:
        return False
    return maintenant < en_utc(doctor.locked_until)


def _echec(db: Session, doctor: Doctor | None, maintenant: datetime, cle: str):
    """Mot de passe ou code faux : compte pour le verrouillage du compte, et laisse une trace dans le journal."""
    s = get_settings()
    if doctor is not None:
        doctor.failed_logins = (doctor.failed_logins or 0) + 1
        if doctor.failed_logins >= s.login_max_attempts:
            doctor.locked_until = maintenant + timedelta(minutes=s.login_lock_minutes)
            doctor.failed_logins = 0
            audit.log(db, doctor.id, "account_locked", "auth", doctor.id)
    # Le médecin voit dans son journal les tentatives échouées sur son compte.
    audit.log(db, doctor.id if doctor else None, "login_failed", "auth")
    db.commit()
    raise ErreurApi(401, cle)


def _second_facteur_valide(db: Session, doctor: Doctor, code: str) -> bool:
    """Code à 6 chiffres (anti-rejeu) ou code de secours (usage unique)."""
    pas = totp.verifier_code(doctor.totp_secret, code, doctor.totp_last_step)
    if pas is not None:
        doctor.totp_last_step = pas
        return True
    restants = totp.consommer_code_de_secours(doctor.totp_recovery_codes, code)
    if restants is not None:
        doctor.totp_recovery_codes = restants
        audit.log(db, doctor.id, "2fa_recovery_code_used", "auth", doctor.id)
        return True
    return False


@router.post("/auth/login", response_model=TokenOut, dependencies=[Depends(login_limiter)])
def login(form: OAuth2PasswordRequestForm = Depends(), otp: str | None = Form(default=None, max_length=20),
          db: Session = Depends(get_db)):
    maintenant = datetime.now(UTC)
    doctor = db.scalar(select(Doctor).where(Doctor.email == form.username.lower()))
    # Le mot de passe est toujours vérifié (même compte inconnu ou verrouillé) : temps de réponse identique.
    ok = verify_password(form.password, doctor.password_hash if doctor else _DUMMY_HASH)

    if doctor is not None and _verrouille(doctor, maintenant):
        # Pendant le verrouillage, même le bon mot de passe est refusé (sinon l'attaquant n'aurait qu'à continuer).
        audit.log(db, doctor.id, "login_refused_locked", "auth", doctor.id)
        db.commit()
        raise ErreurApi(401, ECHEC_CONNEXION)

    if not doctor or not ok:
        _echec(db, doctor, maintenant, ECHEC_CONNEXION)

    if doctor.totp_enabled:
        if not otp:
            raise ErreurApi(401, CODE_REQUIS)  # pas un échec : le front demande maintenant le code
        if not _second_facteur_valide(db, doctor, otp):
            _echec(db, doctor, maintenant, CODE_INVALIDE)  # 6 chiffres devinés au hasard : bloqué par le verrouillage

    doctor.failed_logins, doctor.locked_until = 0, None
    if doctor.fermeture_demandee_le is not None:  # 18.7h : dit seulement à qui a le bon mot de passe
        audit.log(db, doctor.id, "login_refused_closed", "auth", doctor.id)
        db.commit()
        raise ErreurApi(403, "serveur.compte_ferme", date=f"{fermeture.fin_du_delai(doctor):%Y-%m-%d}")
    audit.log(db, doctor.id, "login", "auth", doctor.id)
    db.commit()
    return TokenOut(access_token=create_token(doctor))


# ---------- Double authentification : activation en deux temps, désactivation protégée ----------

@router.post("/auth/2fa/setup", response_model=TotpSetupOut, dependencies=[Depends(login_limiter)])
def setup_2fa(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Étape 1 : nouveau secret (pas encore actif) et QR code à scanner avec l'application d'authentification."""
    if doctor.totp_enabled:
        raise ErreurApi(409, "serveur.double_auth_deja")
    doctor.totp_secret = totp.nouveau_secret()
    audit.log(db, doctor.id, "2fa_setup", "auth", doctor.id)
    db.commit()
    uri = totp.uri_configuration(doctor.totp_secret, doctor.email)
    return TotpSetupOut(secret=doctor.totp_secret, otpauth_uri=uri, qr_code=totp.qr_code(uri))


@router.post("/auth/2fa/enable", response_model=RecoveryCodesOut, dependencies=[Depends(login_limiter)])
def enable_2fa(body: TotpCodeIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Étape 2 : un premier code prouve que le téléphone est bien configuré ; renvoie les codes de secours (une fois)."""
    if doctor.totp_enabled:
        raise ErreurApi(409, "serveur.double_auth_deja")
    if not doctor.totp_secret:
        raise ErreurApi(400, "serveur.scanner_qr")
    pas = totp.verifier_code(doctor.totp_secret, body.code, None)
    if pas is None:
        raise ErreurApi(400, "serveur.code_incorrect")
    codes = totp.nouveaux_codes_de_secours()
    doctor.totp_enabled, doctor.totp_last_step = True, pas
    doctor.totp_recovery_codes = [totp.empreinte(c) for c in codes]
    revoquer_sessions(doctor)  # les sessions ouvertes avec le seul mot de passe sont fermées
    audit.log(db, doctor.id, "2fa_enabled", "auth", doctor.id)
    db.commit()
    return RecoveryCodesOut(recovery_codes=codes, access_token=create_token(doctor))


@router.post("/auth/2fa/disable", status_code=204, dependencies=[Depends(login_limiter)])
def disable_2fa(body: TotpDisableIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Exige le mot de passe ET un code : un vol de session ne suffit pas à retirer la protection."""
    if not doctor.totp_enabled:
        raise ErreurApi(409, "serveur.double_auth_inactive")
    if not verify_password(body.password, doctor.password_hash) or not _second_facteur_valide(db, doctor, body.code):
        audit.log(db, doctor.id, "2fa_disable_failed", "auth", doctor.id)
        db.commit()
        raise ErreurApi(400, "serveur.mdp_ou_code")
    doctor.totp_enabled, doctor.totp_secret = False, None
    doctor.totp_last_step, doctor.totp_recovery_codes = None, None
    audit.log(db, doctor.id, "2fa_disabled", "auth", doctor.id)
    db.commit()
    return Response(status_code=204)


@router.post("/auth/fermeture", dependencies=[Depends(login_limiter)])
def fermer_mon_compte(body: FermetureIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """18.7h : ferme le compte (accès coupé tout de suite, rien d'effacé avant le délai de grâce : app/fermeture.py). Exige
    le mot de passe ET, si la double authentification est activée, un code : un vol de session ne suffit pas."""
    if not verify_password(body.password, doctor.password_hash) or (
            doctor.totp_enabled and not (body.code and _second_facteur_valide(db, doctor, body.code))):
        audit.log(db, doctor.id, "fermeture_refusee", "auth", doctor.id)
        db.commit()
        raise ErreurApi(400, "serveur.mdp_ou_code")
    jusque = fermeture.fermer(db, doctor)
    db.commit()
    return {"efface_apres": jusque.isoformat()}


@router.put("/auth/photo", response_model=DoctorOut)
def set_photo(photo: UploadFile = File(...), db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Photo de profil : recadrée et ré-encodée (app/photos.py) ; le fichier envoyé n'est jamais conservé."""
    contenu = photo.file.read(photos.PHOTO_MAX_OCTETS + 1)
    if len(contenu) > photos.PHOTO_MAX_OCTETS:
        raise ErreurApi(413, "compte.photo_lourde")
    try:
        doctor.photo = photos.normaliser(contenu)
    except photos.PhotoInvalide as e:
        raise HTTPException(415, str(e)) from None
    audit.log(db, doctor.id, "update_photo", "auth", doctor.id)
    db.commit()
    return doctor


@router.get("/auth/photo", response_model=PhotoOut)
def get_photo(doctor: Doctor = Depends(current_doctor)):
    if doctor.photo is None:
        raise ErreurApi(404, "serveur.aucune_photo")
    return PhotoOut(photo="data:image/jpeg;base64," + base64.b64encode(doctor.photo).decode())


@router.delete("/auth/photo", response_model=DoctorOut)
def delete_photo(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    doctor.photo = None
    audit.log(db, doctor.id, "delete_photo", "auth", doctor.id)
    db.commit()
    return doctor


@router.put("/auth/signature", response_model=DoctorOut)
def set_signature(signature: UploadFile = File(...), db: Session = Depends(get_db),
                  doctor: Doctor = Depends(current_doctor)):
    """Signature dessinée à l'écran ou photographiée (étape 12.7) : seule l'encre est gardée (app/signatures.py)."""
    contenu = signature.file.read(photos.PHOTO_MAX_OCTETS + 1)
    if len(contenu) > photos.PHOTO_MAX_OCTETS:
        raise ErreurApi(413, "compte.photo_lourde")
    try:
        doctor.signature = signatures.normaliser(contenu)
    except photos.PhotoInvalide as e:
        raise HTTPException(415, str(e)) from None
    except signatures.SignatureInvalide as e:
        raise ErreurApi(422, e.args[0]) from None
    audit.log(db, doctor.id, "update_signature", "auth", doctor.id)
    db.commit()
    return doctor


@router.get("/auth/signature", response_model=SignatureOut)
def get_signature(doctor: Doctor = Depends(current_doctor)):
    if doctor.signature is None:
        raise ErreurApi(404, "serveur.aucune_signature")
    return SignatureOut(signature="data:image/png;base64," + base64.b64encode(doctor.signature).decode())


@router.delete("/auth/signature", response_model=DoctorOut)
def delete_signature(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    doctor.signature = None
    audit.log(db, doctor.id, "delete_signature", "auth", doctor.id)
    db.commit()
    return doctor


@router.get("/auth/cle-audio", response_model=CleAudioOut)
def cle_audio(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Étape 14.3b2 : clé qui chiffre, dans le navigateur, l'audio d'une écoute en direct gardé sur le poste (IndexedDB)
    jusqu'à son arrivée au serveur. Donnée seulement au médecin connecté et jamais écrite sur le poste : un ordinateur
    volé ne laisse rien lire sans le mot de passe. La même à chaque connexion (reprise après une déconnexion)."""
    if doctor.cle_audio is None:
        # Écrite seulement si le médecin n'en a pas encore : deux onglets qui la demandent en même temps reçoivent la
        # même (la seconde clé tirée rendrait illisible l'audio chiffré avec la première).
        db.execute(update(Doctor).where(Doctor.id == doctor.id, Doctor.cle_audio.is_(None))
                   .values(cle_audio=secrets.token_bytes(32)))
        db.commit()
        db.refresh(doctor, ["cle_audio"])
    return CleAudioOut(cle=base64.b64encode(doctor.cle_audio).decode())


@router.post("/auth/logout", status_code=204)
def logout(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Déconnexion réelle : le jeton est révoqué côté serveur (et ceux des autres appareils du médecin)."""
    revoquer_sessions(doctor)
    audit.log(db, doctor.id, "logout", "auth", doctor.id)
    db.commit()
    return Response(status_code=204)


@router.post("/auth/password", response_model=TokenOut, dependencies=[Depends(login_limiter)])
def change_password(body: PasswordChangeIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Change le mot de passe ; toutes les autres sessions sont fermées, celle-ci continue avec un nouveau jeton."""
    if not verify_password(body.current_password, doctor.password_hash):
        audit.log(db, doctor.id, "password_change_failed", "auth", doctor.id)
        db.commit()
        raise ErreurApi(400, "serveur.mdp_actuel")
    doctor.password_hash = hash_password(body.new_password)
    revoquer_sessions(doctor)
    audit.log(db, doctor.id, "password_changed", "auth", doctor.id)
    db.commit()
    return TokenOut(access_token=create_token(doctor))


@router.get("/auth/preferences", response_model=PreferencesIO)
def get_preferences(doctor: Doctor = Depends(current_doctor)):
    return PreferencesIO(preferences=doctor.prompt_personnalise or "")


@router.put("/auth/preferences", response_model=PreferencesIO)
def set_preferences(body: PreferencesIO, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Appliquées ensuite à chaque compte-rendu et à Jarvis, pour la forme uniquement (voir llm.bloc_preferences)."""
    doctor.prompt_personnalise = body.preferences.strip() or None
    audit.log(db, doctor.id, "preferences_updated", "auth", doctor.id)  # jamais le contenu
    db.commit()
    return PreferencesIO(preferences=doctor.prompt_personnalise or "")


# ---------- Mot de passe oublié ----------
MESSAGE_OUBLI = "serveur.oubli"  # réponse identique que le compte existe ou non


@router.post("/auth/password/forgot", status_code=202, dependencies=[Depends(login_limiter)])
def forgot_password(body: PasswordForgotIn, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Toujours la même réponse, et l'e-mail part en arrière-plan (même temps de réponse) : on ne révèle pas quels
    e-mails ont un compte. Le jeton n'est stocké que sous forme d'empreinte, et voyage après le « # » du lien
    (jamais envoyé au serveur, donc absent des journaux)."""
    s = get_settings()
    doctor = db.scalar(select(Doctor).where(Doctor.email == body.email.strip().lower()))
    if doctor is not None:
        jeton = secrets.token_urlsafe(32)
        doctor.reset_token_hash = empreinte_jeton(jeton)
        doctor.reset_token_expires = datetime.now(UTC) + timedelta(minutes=s.password_reset_minutes)
        audit.log(db, doctor.id, "password_reset_requested", "auth", doctor.id)
        db.commit()
        lien = f"{s.app_base_url.rstrip('/')}/#/reinitialiser/{jeton}"
        # Dans la langue du COMPTE (étape 11.8g-2) : n'importe qui peut taper l'adresse, c'est le médecin qui lit.
        langue = doctor.langue
        texte = t("email.reinit_texte", langue=langue, medecin=t("medecin.titre", langue=langue, nom=doctor.full_name),
                  minutes=s.password_reset_minutes, lien=lien)
        background.add_task(emails.envoyer, doctor.email, t("email.reinit_sujet", langue=langue), texte, langue)
    return {"detail": t(MESSAGE_OUBLI)}


@router.post("/auth/password/reset", status_code=204, dependencies=[Depends(login_limiter)])
def reset_password(body: PasswordResetIn, db: Session = Depends(get_db)):
    """Nouveau mot de passe via le lien reçu : usage unique, sessions fermées, verrouillage levé. La double
    authentification reste exigée à la connexion (l'accès à la boîte mail ne suffit pas)."""
    doctor = db.scalar(select(Doctor).where(Doctor.reset_token_hash == empreinte_jeton(body.token)))
    expire = en_utc(doctor.reset_token_expires) if doctor else None
    if doctor is None or expire is None or datetime.now(UTC) > expire:
        raise ErreurApi(400, "serveur.lien_invalide")
    doctor.password_hash = hash_password(body.new_password)
    doctor.reset_token_hash = doctor.reset_token_expires = None  # usage unique
    doctor.failed_logins, doctor.locked_until = 0, None
    revoquer_sessions(doctor)
    audit.log(db, doctor.id, "password_reset", "auth", doctor.id)
    db.commit()
    return Response(status_code=204)


@router.post("/auth/refresh", response_model=TokenOut)
def refresh_token(token: str = Depends(oauth2_scheme), doctor: Doctor = Depends(current_doctor)):
    """Session glissante : le front l'appelle tant que le médecin est actif. Un jeton expiré ne peut pas être renouvelé.
    L'heure de la connexion est gardée : 12 h après, il faut se reconnecter (14.3e)."""
    return TokenOut(access_token=create_token(doctor, connexion=connexion_du_jeton(token)))


@router.get("/auth/me", response_model=DoctorOut)
def me(doctor: Doctor = Depends(current_doctor)):
    return doctor


@router.put("/auth/profil", response_model=DoctorOut)
def update_profile(body: ProfilIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Informations professionnelles (en-tête des PDF, documents de Jarvis). L'e-mail de connexion ne change pas ici."""
    for champ, valeur in body.model_dump().items():
        setattr(doctor, champ, valeur)
    audit.log(db, doctor.id, "update_profile", "auth", doctor.id)
    db.commit()
    return doctor


@router.put("/auth/reglages", response_model=DoctorOut)
def update_reglages(body: ReglagesIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Réglages de l'application (étapes 11.6, 11.7) : retenus sur le compte, donc sur tous les appareils du médecin.
    Seuls les réglages envoyés changent."""
    for champ, valeur in body.model_dump(exclude_none=True).items():
        setattr(doctor, champ, valeur)
    audit.log(db, doctor.id, "update_reglages", "auth", doctor.id)
    db.commit()
    return doctor


@router.get("/audit", response_model=list[AuditOut])
def my_audit(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db),
             doctor: Doctor = Depends(current_doctor)):
    q = select(AuditLog).where(AuditLog.doctor_id == doctor.id).order_by(AuditLog.id.desc()).limit(limit)
    return db.scalars(q).all()

