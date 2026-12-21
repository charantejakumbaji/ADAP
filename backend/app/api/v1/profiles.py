from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.core.errors import ApiError
from app.db.models import StudentProfile, User
from app.db.session import get_db
from app.schemas.profile import ProfileCreate, ProfilePatch, ProfileView

router = APIRouter(prefix="/me/profile", tags=["profile"])
Database = Annotated[Session, Depends(get_db)]
Student = Annotated[User, Depends(get_current_user)]


def get_my_profile(user: Student, db: Database) -> StudentProfile:
    """The primary key always comes from the authenticated session."""
    profile = db.get(StudentProfile, user.id)
    if profile is None:
        raise ApiError(404, "PROFILE_NOT_FOUND", "Set up your student profile first.")
    return profile


MyProfile = Annotated[StudentProfile, Depends(get_my_profile)]


@router.post("", response_model=ProfileView, status_code=201)
def create_profile(data: ProfileCreate, user: Student, db: Database):
    profile = StudentProfile(user_id=user.id, **data.model_dump())
    db.add(profile)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.get(StudentProfile, user.id):
            raise ApiError(409, "PROFILE_EXISTS", "Profile already exists. Use Edit profile.") from None
        raise
    return profile


@router.get("", response_model=ProfileView)
def read_profile(profile: MyProfile):
    return profile


@router.patch("", response_model=ProfileView)
def update_profile(data: ProfilePatch, profile: MyProfile, db: Database):
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)
    profile.version += 1
    db.commit()
    return profile


@router.delete("", status_code=204)
def delete_profile(profile: MyProfile, db: Database):
    db.delete(profile)
    db.commit()
    return Response(status_code=204)
