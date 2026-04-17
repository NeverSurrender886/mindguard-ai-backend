"""
情绪记录路由
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
import base64
import json

from ..database import db_manager
from ..ai_engine import ai_engine
from ..main import security, get_current_user
from ..config import settings

router = APIRouter()

class MoodEntryCreate(BaseModel):
    mood_score: int = Field(..., ge=1, le=10)
    emotions: List[str]
    note: Optional[str] = Field(None, max_length=2000)
    voice_note: Optional[str] = None
    context: Optional[Dict[str, Any]] = None
    is_private: bool = False  # 是否仅自己可见

@router.post("/record")
async def record_mood(
    entry: MoodEntryCreate,
    current_user: str = Depends(get_current_user)
):
    """记录情绪"""
    # AI分析
    text = entry.note or f"情绪评分: {entry.mood_score}"
    analysis = await ai_engine.analyze_text(text)
    
    # 语音情绪分析（如果有）
    voice_analysis = None
    if entry.voice_note:
        try:
            audio_bytes = base64.b64decode(entry.voice_note.split(",")[1])
            # 这里可以添加语音分析逻辑
        except Exception as e:
            print(f"语音分析失败: {e}")
    
    # 危机评估
    crisis_level = calculate_crisis_level(analysis, voice_analysis)
    
    # 生成建议
    recommendations = generate_recommendations(
        analysis["primary_emotion"],
        crisis_level,
        entry.mood_score
    )
    
    # 存储前加密敏感字段
    from cryptography.fernet import Fernet
    f = Fernet(settings.ENCRYPTION_KEY.encode())
    
    note_encrypted = f.encrypt(entry.note.encode()).decode() if entry.note else None
    
    # 构建上下文
    context = entry.context or {}
    context["is_private"] = entry.is_private
    context["ai_source"] = analysis.get("source", "unknown")
    
    # 存入数据库
    entry_id = await db_manager.execute(
        """INSERT INTO mood_entries 
           (user_id, mood_score, emotions, note_encrypted, context,
            ai_analysis, crisis_level, recommendations, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
           """,
        current_user,
        entry.mood_score,
        str(entry.emotions),
        note_encrypted,
        json.dumps(context),
        json.dumps(analysis),
        crisis_level,
        recommendations,
        datetime.utcnow()
    )
    
    # 危机预警
    if crisis_level >= 3:  # HIGH or EMERGENCY
        await trigger_crisis_protocol(current_user, crisis_level, analysis)
    
    return {
        "id": entry_id,
        "analysis": {
            "emotion": analysis["primary_emotion"],
            "crisis_level": crisis_level,
            "confidence": analysis["confidence"]
        },
        "recommendations": recommendations,
        "emergency_contact": settings.CRISIS_HOTLINE if crisis_level >= 2 else None
    }

def calculate_crisis_level(analysis: Dict, voice: Optional[Dict] = None) -> int:
    """计算危机等级 0-4"""
    score = 0
    
    # 风险标记
    for flag in analysis.get("risk_flags", []):
        score += 40 if flag["severity"] == "high" else 20
    
    # 情绪强度
    emotions = analysis.get("emotion_vector", {})
    if emotions.get("sadness", 0) > 0.6:
        score += 15
    if emotions.get("anxiety", 0) > 0.7:
        score += 10
    
    # 映射
    if score >= 60: return 4  # EMERGENCY
    if score >= 40: return 3  # HIGH
    if score >= 25: return 2  # MEDIUM
    if score >= 10: return 1  # LOW
    return 0  # NONE

async def trigger_crisis_protocol(user_id: str, level: int, analysis: Dict):
    """触发危机协议"""
    # 记录到Redis队列
    alert = {
        "user_id": user_id,
        "level": level,
        "timestamp": datetime.utcnow().isoformat(),
        "flags": analysis.get("risk_flags", [])
    }
    # 这里可以添加Redis队列逻辑
    
    # TODO: 发送通知给管理员/邮件/短信
    if level >= 4:  # 紧急
        print(f"🚨 紧急危机: 用户 {user_id} 需要干预")

def generate_recommendations(emotion: str, crisis_level: int, mood_score: int) -> str:
    """生成建议"""
    recommendations = []
    
    if crisis_level >= 3:
        recommendations.append("请立即联系心理健康专业人士或拨打危机热线")
    elif crisis_level >= 2:
        recommendations.append("建议寻求专业心理咨询")
    
    # 根据情绪生成建议
    emotion_recommendations = {
        "sadness": ["尝试进行一些轻度运动", "与朋友或家人交流", "听一些积极的音乐"],
        "anxiety": ["尝试深呼吸练习", "进行渐进式肌肉放松", "减少咖啡因摄入"],
        "anger": ["尝试短暂离开触发环境", "进行身体活动释放情绪", "练习正念冥想"],
        "fear": ["尝试面对恐惧的源头", "寻求支持和安慰", "练习放松技巧"],
        "joy": ["保持积极的生活方式", "与他人分享你的快乐", "设定新的目标"],
        "calm": ["继续保持当前的生活方式", "尝试新的放松技巧", "帮助他人"]
    }
    
    if emotion in emotion_recommendations:
        recommendations.extend(emotion_recommendations[emotion])
    
    # 根据情绪评分生成建议
    if mood_score <= 3:
        recommendations.append("给自己更多的休息和关爱")
    elif mood_score >= 8:
        recommendations.append("继续保持积极的心态")
    
    return "\n".join(recommendations)