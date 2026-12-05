from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.security import create_access_token, hash_password, is_password_hash, verify_password
from app.db.session import get_session
from app.models.models import User
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, UserResponse

router = APIRouter()


@router.post("/register")
async def register(request: RegisterRequest, session: AsyncSession = Depends(get_session)) -> AuthResponse:
    """Registers a new user account and returns an access token."""
    statement = select(User).where(User.username == request.username)
    results = await session.execute(statement)
    if results.scalars().first():
        raise HTTPException(status_code=400, detail="Username already exists")

    new_user = User(username=request.username, password_hash=hash_password(request.password))
    session.add(new_user)
    await session.commit()
    await session.refresh(new_user)
    return AuthResponse(
        access_token=create_access_token(subject=new_user.id),
        user=UserResponse(id=new_user.id, username=new_user.username),
    )


@router.post("/login")
async def login(request: LoginRequest, session: AsyncSession = Depends(get_session)) -> AuthResponse:
    """Authenticates a user, upgrades legacy plaintext passwords, and returns an access token."""
    statement = select(User).where(User.username == request.username)
    results = await session.execute(statement)
    user = results.scalars().first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid username or password")

    stored_password = user.password_hash
    legacy_plaintext_match = not is_password_hash(stored_password) and stored_password == request.password
    if not legacy_plaintext_match and not verify_password(request.password, stored_password):
        raise HTTPException(status_code=400, detail="Invalid username or password")

    if legacy_plaintext_match:
        user.password_hash = hash_password(request.password)
        session.add(user)
        await session.commit()
        await session.refresh(user)

    return AuthResponse(
        access_token=create_access_token(subject=user.id),
        user=UserResponse(id=user.id, username=user.username),
    )
