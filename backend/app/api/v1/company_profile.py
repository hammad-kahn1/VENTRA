"""Single-company profile endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import get_current_principal, require_permission
from app.database.session import get_db_session
from app.models.company_profile import CompanyProfile
from app.models.identity import User
from app.schemas.company_profile import (
    CompanyProfileCreate,
    CompanyProfileRead,
    CompanyProfileUpdate,
)
from app.services.audit import record_audit_event

router = APIRouter()
_PROFILE_ID = 1
_MANAGE_PERMISSION = "company_profile:manage"


def _profile_values(payload: CompanyProfileCreate | CompanyProfileUpdate) -> dict[str, object]:
    values = payload.model_dump()
    for field in ("email", "website"):
        if values[field] is not None:
            values[field] = str(values[field])
    return values


def _not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Company profile is not configured.",
    )


@router.get("", response_model=CompanyProfileRead)
def read_company_profile(
    _principal=Depends(get_current_principal),
    session: Session = Depends(get_db_session, scope="function"),
) -> CompanyProfileRead:
    """Read the single company profile as any authenticated active user."""
    profile = session.get(CompanyProfile, _PROFILE_ID)
    if profile is None:
        raise _not_found()
    return CompanyProfileRead.model_validate(profile)


@router.post("", response_model=CompanyProfileRead, status_code=status.HTTP_201_CREATED)
def create_company_profile(
    payload: CompanyProfileCreate,
    administrator: User = Depends(require_permission(_MANAGE_PERMISSION)),
    session: Session = Depends(get_db_session, scope="function"),
) -> CompanyProfileRead:
    """Create the company profile once; concurrent duplicate creates return 409."""
    if session.get(CompanyProfile, _PROFILE_ID) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Company profile already exists.",
        )

    profile = CompanyProfile(id=_PROFILE_ID, **_profile_values(payload))
    try:
        with session.begin_nested():
            session.add(profile)
            session.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Company profile already exists.",
        ) from exc
    record_audit_event(
        session,
        actor_id=administrator.id,
        action="company_profile.created",
        entity_type="company_profile",
        entity_id=str(_PROFILE_ID),
        metadata={"changed_fields": list(payload.model_fields_set)},
    )
    return CompanyProfileRead.model_validate(profile)


@router.put("", response_model=CompanyProfileRead)
def update_company_profile(
    payload: CompanyProfileUpdate,
    administrator: User = Depends(require_permission(_MANAGE_PERMISSION)),
    session: Session = Depends(get_db_session, scope="function"),
) -> CompanyProfileRead:
    """Replace company profile fields; a missing profile returns 404."""
    profile = session.get(CompanyProfile, _PROFILE_ID)
    if profile is None:
        raise _not_found()
    values = _profile_values(payload)
    changed_fields = [field for field, value in values.items() if getattr(profile, field) != value]
    for field, value in values.items():
        setattr(profile, field, value)
    session.flush()
    record_audit_event(
        session,
        actor_id=administrator.id,
        action="company_profile.updated",
        entity_type="company_profile",
        entity_id=str(_PROFILE_ID),
        metadata={"changed_fields": changed_fields},
    )
    return CompanyProfileRead.model_validate(profile)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_company_profile(
    administrator: User = Depends(require_permission(_MANAGE_PERMISSION)),
    session: Session = Depends(get_db_session, scope="function"),
) -> Response:
    """Remove the profile as an administrator; identity and user rows are untouched."""
    profile = session.get(CompanyProfile, _PROFILE_ID)
    if profile is None:
        raise _not_found()
    session.delete(profile)
    record_audit_event(
        session,
        actor_id=administrator.id,
        action="company_profile.deleted",
        entity_type="company_profile",
        entity_id=str(_PROFILE_ID),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
