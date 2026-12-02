"""Pydantic schemas for the breakout rooms API."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class BreakoutMember(BaseModel):
    participantId: int
    userId: Optional[int] = None
    displayName: str
    role: str
    initial: str
    avatarUrl: Optional[str] = None
    joinedAt: Optional[int] = None


class BreakoutRoomRead(BaseModel):
    id: int
    name: str
    displayOrder: int
    members: list[BreakoutMember] = Field(default_factory=list)


class AvailableParticipant(BaseModel):
    participantId: int
    userId: Optional[int] = None
    displayName: str
    role: str
    initial: str
    assignedRoomId: Optional[int] = None


class BreakoutSessionRead(BaseModel):
    id: int
    meetingId: str
    mode: int
    status: str
    createdAt: int
    openedAt: Optional[int] = None
    closedAt: Optional[int] = None
    rooms: list[BreakoutRoomRead] = Field(default_factory=list)
    availableParticipants: list[AvailableParticipant] = Field(default_factory=list)


class BreakoutSessionResponse(BaseModel):
    status: bool = True
    errorCode: int = 0
    errorMessage: Optional[str] = None
    result: Optional[BreakoutSessionRead] = None


class CreateBreakoutSessionRequest(BaseModel):
    # 1..50 rooms; mode 0=automatic, 1=manual, 2=let participants choose.
    rooms: int = Field(default=1, ge=1, le=50)
    mode: Literal[0, 1, 2] = 0


class AddRoomRequest(BaseModel):
    name: Optional[str] = None


class RenameRoomRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class AssignRoomRequest(BaseModel):
    participantIds: list[int] = Field(default_factory=list)
