from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import asyncio
import hashlib
import jwt
import json
from cryptography.fernet import Fernet
from contextlib import asynccontextmanager
import os

# 设置 Hugging Face 国内镜像源
os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'

from .config import settings
from .ai_engine import RobustEmotionAIEngine

# 安全
security = HTTPBearer()

# AI引擎
ai_engine = RobustEmotionAIEngine()

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期"""
    # 启动
    print(f"{settings.APP_NAME} 启动成功")
    yield
    
    # 关闭
    print("应用已关闭")

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 辅助函数
def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    # 简化验证，直接返回用户ID
    return "1"

# 数据模型
class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: str
    password: str = Field(..., min_length=8)
    age: Optional[int] = Field(None, ge=13, le=100)
    gender: Optional[str] = None

class MoodEntry(BaseModel):
    mood_score: int = Field(..., ge=1, le=10)
    emotions: List[str]
    note: Optional[str] = Field(None, max_length=1000)
    show_record: bool = False
    voice_note: Optional[str] = None
    context: Optional[Dict[str, Any]] = None

class ChatMessage(BaseModel):
    message: str
    session_id: Optional[str] = None
    message_type: str = "text"

# API路由
@app.get("/")
async def root():
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running",
        "features": ["emotion_analysis", "crisis_detection", "privacy_protection"]
    }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "database": "disabled",
        "ai_engine": "ready"
    }

class UserLogin(BaseModel):
    email: str
    password: str

@app.post("/api/auth/register")
async def register(user: UserCreate):
    """用户注册"""
    # 生成一个虚拟的用户ID
    user_id = "virtual_user_" + str(int(datetime.utcnow().timestamp()))
    
    # 生成token
    access_token = create_access_token(data={"sub": str(user_id)})
    
    return {
        "user_id": str(user_id), 
        "username": user.username,
        "access_token": access_token,
        "message": "注册成功"
    }

@app.post("/api/auth/login")
async def login(user: UserLogin):
    """用户登录"""
    # 测试账号硬编码验证
    test_email = "demo@example.com"
    test_password = "12345678"
    
    if user.email == test_email and user.password == test_password:
        # 测试账号登录成功
        access_token = create_access_token(data={"sub": "test_user_id"})
        return {
            "user_id": "test_user_id",
            "username": "demo_user",
            "access_token": access_token,
            "message": "登录成功"
        }
    
    # 简化登录，直接返回成功
    access_token = create_access_token(data={"sub": "1"})
    return {
        "user_id": "1",
        "username": "用户",
        "access_token": access_token,
        "message": "登录成功"
    }

@app.post("/api/mood/record")
async def record_mood(
    entry: MoodEntry,
    current_user: str = Depends(get_current_user)
):
    """记录情绪"""
    # 模拟AI分析
    analysis = {
        "primary_emotion": "neutral",
        "confidence": 0.8,
        "risk_flags": False
    }
    
    # 危机评估
    crisis_level = 0
    if analysis.get("risk_flags"):
        crisis_level = 3
    
    # 生成建议
    recommendations = ["建议进行放松练习"]
    
    return {
        "status": "recorded",
        "analysis": {
            "primary_emotion": analysis["primary_emotion"],
            "crisis_level": crisis_level,
            "confidence": analysis["confidence"]
        },
        "recommendations": recommendations
    }

@app.websocket("/api/chat/ws")
async def websocket_chat(websocket: WebSocket):
    """实时AI聊天"""
    await websocket.accept()
    
    try:
        while True:
            data = await websocket.receive_json()
            message = data.get("message", "")
            
            # 模拟情绪分析
            analysis = {
                "primary_emotion": "neutral",
                "confidence": 0.8
            }
            
            # 生成回应
            response = f"我理解你现在的{analysis['primary_emotion']}情绪。"
            
            await websocket.send_json({
                "type": "message",
                "content": response
            })
            
    except WebSocketDisconnect:
        pass

@app.get("/api/dashboard")
async def get_dashboard(current_user: str = Depends(get_current_user)):
    """获取仪表盘数据"""
    return {
        "mood_trend": [],
        "weekly_comparison": {
            "this_week": 7.5,
            "last_week": 7.0,
            "change": 0.5
        },
        "insights": ["你的情绪状态稳定"],
        "safety_status": "状态良好",
        "recommended_content": [{"type": "general", "title": "每日正念练习"}]
    }

@app.post("/api/assessment/submit")
async def submit_assessment(
    assessment_data: Dict[str, Any],
    current_user: str = Depends(get_current_user)
):
    """提交评估结果"""
    return {
        "status": "submitted",
        "message": "评估结果已提交"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)