"""
Database Schemas

Define your MongoDB collection schemas here using Pydantic models.
Each model name (lowercased) maps to a MongoDB collection.

This app uses these core collections by default:
- user
- post
- comment
- message
- conversation
- notification
- community
- story
"""

from pydantic import BaseModel, Field, EmailStr
from typing import Optional, List, Literal
from datetime import datetime


class User(BaseModel):
    handle: str = Field(..., description="Unique username/handle")
    name: str = Field(..., description="Display name")
    email: EmailStr
    password_hash: str = Field(..., description="Hashed password")
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    badges: List[str] = Field(default_factory=list)
    status: Optional[str] = None
    mood: Optional[str] = None
    is_verified: bool = False
    created_at: Optional[datetime] = None


class Post(BaseModel):
    author_id: str
    content: Optional[str] = None
    media_urls: List[str] = Field(default_factory=list)
    post_type: Literal["text", "image", "video", "voice", "poll", "story", "mood", "ai"] = "text"
    visibility: Literal["public", "friends", "private"] = "public"
    tags: List[str] = Field(default_factory=list)
    like_count: int = 0
    comment_count: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class Comment(BaseModel):
    post_id: str
    author_id: str
    content: Optional[str] = None
    parent_id: Optional[str] = None  # Threading
    reaction: Optional[str] = None
    voice_url: Optional[str] = None
    gif_url: Optional[str] = None
    created_at: Optional[datetime] = None


class Conversation(BaseModel):
    member_ids: List[str]
    title: Optional[str] = None
    created_at: Optional[datetime] = None


class Message(BaseModel):
    conversation_id: str
    sender_id: str
    text: Optional[str] = None
    voice_url: Optional[str] = None
    created_at: Optional[datetime] = None


class Notification(BaseModel):
    user_id: str
    kind: Literal["like", "comment", "follow", "mention", "system"] = "system"
    title: str
    body: Optional[str] = None
    read: bool = False
    created_at: Optional[datetime] = None


class Community(BaseModel):
    name: str
    description: Optional[str] = None
    is_private: bool = False
    member_ids: List[str] = Field(default_factory=list)
    created_at: Optional[datetime] = None


class Story(BaseModel):
    author_id: str
    media_url: str
    caption: Optional[str] = None
    effects: List[str] = Field(default_factory=list)
    music: Optional[str] = None
    expires_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
