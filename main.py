import os
from typing import List, Optional
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI, HTTPException, Depends, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from jose import JWTError, jwt
from passlib.context import CryptContext
from bson import ObjectId

from database import db, create_document, get_documents
from schemas import User, Post, Comment, Message, Conversation, Notification

# Auth settings
SECRET_KEY = os.getenv("SECRET_KEY", "supersecretkey")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

app = FastAPI(title="Futuristic Social Platform API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Utilities
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


# Simple dependency to get current user from token (header: Authorization: Bearer <token>)
from fastapi import Header

async def get_current_user(authorization: Optional[str] = Header(default=None)) -> dict:
    if not authorization:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        scheme, token = authorization.split()
        if scheme.lower() != "bearer":
            raise ValueError("Invalid auth scheme")
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
        user = db["user"].find_one({"_id": ObjectId(user_id)})
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        user["_id"] = str(user["_id"])  # stringify
        return user
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


@app.get("/")
def root():
    return {"message": "Futuristic Social Platform API running"}


# Auth endpoints
class SignupRequest(BaseModel):
    handle: str
    name: str
    email: str
    password: str


@app.post("/auth/signup", response_model=Token)
def signup(data: SignupRequest):
    # uniqueness checks
    if db["user"].find_one({"$or": [{"handle": data.handle}, {"email": data.email}] }):
        raise HTTPException(status_code=400, detail="Handle or email already exists")
    user = User(
        handle=data.handle,
        name=data.name,
        email=data.email,
        password_hash=get_password_hash(data.password),
        badges=["new"],
        is_verified=False,
        created_at=datetime.now(timezone.utc),
    )
    user_id = create_document("user", user)
    token = create_access_token({"sub": user_id})
    return Token(access_token=token)


class LoginRequest(BaseModel):
    email_or_handle: str
    password: str


@app.post("/auth/login", response_model=Token)
def login(data: LoginRequest):
    user = db["user"].find_one({"$or": [{"email": data.email_or_handle}, {"handle": data.email_or_handle}]})
    if not user or not verify_password(data.password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token({"sub": str(user["_id"])})
    return Token(access_token=token)


# Feed endpoints
@app.get("/posts")
def list_posts(limit: int = 25):
    posts = get_documents("post", {}, limit)
    # Join author minimal info
    for p in posts:
        p["_id"] = str(p["_id"])
        author = db["user"].find_one({"_id": p.get("author_id") if isinstance(p.get("author_id"), ObjectId) else ObjectId(p.get("author_id"))}) if p.get("author_id") else None
        if author:
            p["author"] = {"handle": author.get("handle"), "name": author.get("name"), "avatar_url": author.get("avatar_url"), "_id": str(author["_id"]) }
    return {"items": posts}


class CreatePostRequest(BaseModel):
    content: Optional[str] = None
    media_urls: Optional[List[str]] = None
    post_type: Optional[str] = "text"
    visibility: Optional[str] = "public"


@app.post("/posts")
def create_post(req: CreatePostRequest, user=Depends(get_current_user)):
    post = Post(
        author_id=user["_id"],
        content=req.content,
        media_urls=req.media_urls or [],
        post_type=req.post_type or "text",
        visibility=req.visibility or "public",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    post_id = create_document("post", post)
    return {"_id": post_id}


# Comments
class CreateCommentRequest(BaseModel):
    post_id: str
    content: Optional[str] = None
    parent_id: Optional[str] = None


@app.post("/comments")
def create_comment(req: CreateCommentRequest, user=Depends(get_current_user)):
    if not db["post"].find_one({"_id": ObjectId(req.post_id)}):
        raise HTTPException(status_code=404, detail="Post not found")
    comment = Comment(
        post_id=req.post_id,
        author_id=user["_id"],
        content=req.content,
        parent_id=req.parent_id,
        created_at=datetime.now(timezone.utc),
    )
    comment_id = create_document("comment", comment)
    return {"_id": comment_id}


@app.get("/comments/{post_id}")
def list_comments(post_id: str):
    comments = get_documents("comment", {"post_id": post_id}, None)
    for c in comments:
        c["_id"] = str(c["_id"])
    return {"items": comments}


# Simple AI assistant stubs
class AIRequest(BaseModel):
    task: str
    text: Optional[str] = None


@app.post("/ai/assist")
def ai_assist(req: AIRequest):
    # Stub logic for demo purposes
    if req.task == "rewrite":
        return {"result": (req.text or "").strip().capitalize() + " ✨"}
    if req.task == "ideas":
        return {"result": ["Share a memory with a photo", "Ask your friends a question", "Post a 10s vibe video"]}
    return {"result": "Coming soon"}


# Chat via WebSocket (basic real-time)
class ConnectionManager:
    def __init__(self):
        self.active: dict[str, List[WebSocket]] = {}

    async def connect(self, conversation_id: str, websocket: WebSocket):
        await websocket.accept()
        self.active.setdefault(conversation_id, []).append(websocket)

    def disconnect(self, conversation_id: str, websocket: WebSocket):
        if conversation_id in self.active and websocket in self.active[conversation_id]:
            self.active[conversation_id].remove(websocket)

    async def broadcast(self, conversation_id: str, message: dict):
        for ws in self.active.get(conversation_id, []):
            await ws.send_json(message)


manager = ConnectionManager()


@app.websocket("/ws/chat/{conversation_id}")
async def websocket_endpoint(websocket: WebSocket, conversation_id: str):
    await manager.connect(conversation_id, websocket)
    try:
        while True:
            data = await websocket.receive_json()
            # Persist message
            msg = Message(
                conversation_id=conversation_id,
                sender_id=data.get("sender_id", ""),
                text=data.get("text"),
                created_at=datetime.now(timezone.utc),
            )
            _ = create_document("message", msg)
            await manager.broadcast(conversation_id, {"type": "message", "data": msg.model_dump()})
    except WebSocketDisconnect:
        manager.disconnect(conversation_id, websocket)


# Health & DB test
@app.get("/test")
def test_database():
    response = {
        "backend": "✅ Running",
        "database": "❌ Not Available",
        "database_url": None,
        "database_name": None,
        "connection_status": "Not Connected",
        "collections": []
    }
    try:
        if db is not None:
            response["database"] = "✅ Available"
            response["database_url"] = "✅ Configured"
            response["database_name"] = db.name
            response["connection_status"] = "Connected"
            response["collections"] = db.list_collection_names()[:10]
        else:
            response["database"] = "⚠️  Available but not initialized"
    except Exception as e:
        response["database"] = f"❌ Error: {str(e)[:50]}"
    return response


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
