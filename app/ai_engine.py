"""
增强版AI引擎 - 支持多模型回退
"""
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification, pipeline
import numpy as np
from typing import Dict, Any, Optional, List
import aiohttp
import asyncio
import json
import os

class RobustEmotionAIEngine:
    """强健的AI引擎: 本地模型 + API调用 + 规则引擎"""
    
    def __init__(self):
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.local_model = None
        self.tokenizer = None
        self.zero_shot = None
        self.doubao_config = {
            "api_key": os.getenv("DOUBAO_API_KEY", ""),
            "endpoint": "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
            "model": "ep-20240613113856-j2g8l"
        }
        self._init_local_models()
        
    def _init_local_models(self):
        """初始化本地情感分析模型"""
        try:
            # 使用轻量级情感分析模型(~100MB)
            model_name = "uer/roberta-base-finetuned-jd-binary-chinese"
            self.tokenizer = AutoTokenizer.from_pretrained(
                model_name, 
                cache_dir="./model_cache",
                local_files_only=False
            )
            self.local_model = AutoModelForSequenceClassification.from_pretrained(
                model_name,
                cache_dir="./model_cache"
            ).to(self.device).eval()
            
            # 初始化零样本分类器(多语言)
            self.zero_shot = pipeline(
                "zero-shot-classification",
                model="MoritzLaurer/mDeBERTa-v3-base-mnli-xnli",
                device=0 if torch.cuda.is_available() else -1
            )
            print("本地AI模型加载成功")
            
        except Exception as e:
            print(f"本地模型加载失败: {e}, 将使用API+规则模式")
            self.local_model = None
    
    async def analyze_text(self, text: str) -> Dict[str, Any]:
        """分析文本情感: 本地模型 -> API -> 规则"""
        
        # 1. 优先使用本地模型(最快)
        if self.local_model and self.tokenizer:
            try:
                return await self._local_analysis(text)
            except Exception as e:
                print(f"本地模型分析失败: {e}")
        
        # 2. 尝试API分析
        if self.doubao_config["api_key"]:
            try:
                return await self._api_analysis(text)
            except Exception as e:
                print(f"API分析失败: {e}")
        
        # 3. 兜底: 规则引擎
        return self._rule_analysis(text)
    
    async def _local_analysis(self, text: str) -> Dict[str, Any]:
        """本地模型分析"""
        inputs = self.tokenizer(
            text, 
            return_tensors="pt", 
            truncation=True, 
            max_length=512,
            padding=True
        ).to(self.device)
        
        with torch.no_grad():
            outputs = self.local_model(**inputs)
            probs = torch.softmax(outputs.logits, dim=-1)
            positive_score = probs[0][1].item()
        
        # 细粒度分类
        candidate_labels = ["快乐", "悲伤", "愤怒", "焦虑", "恐惧", "平静"]
        zero_shot_result = self.zero_shot(text, candidate_labels)
        
        emotion_vector = {
            label: score 
            for label, score in zip(zero_shot_result["labels"], zero_shot_result["scores"])
        }
        
        # 标准化为英文key
        mapping = {
            "快乐": "joy", "悲伤": "sadness", "愤怒": "anger",
            "焦虑": "anxiety", "恐惧": "fear", "平静": "calm"
        }
        standardized = {mapping.get(k, k): v for k, v in emotion_vector.items()}
        
        # 风险检测
        risk_flags = self._detect_risks(text)
        
        # 确定主情感
        dominant = max(standardized, key=standardized.get)
        
        return {
            "primary_emotion": dominant,
            "emotion_vector": standardized,
            "intensity": standardized[dominant],
            "confidence": max(standardized.values()),
            "keywords": self._extract_keywords(text, standardized),
            "risk_flags": risk_flags,
            "source": "local_model"
        }
    
    async def _api_analysis(self, text: str) -> Dict[str, Any]:
        """API分析"""
        headers = {
            "Authorization": f"Bearer {self.doubao_config['api_key']}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": self.doubao_config["model"],
            "messages": [
                {
                    "role": "system",
                    "content": "你是一个专业的情感分析AI助手。请分析用户的情绪状态，返回JSON格式：\n{\n    \"primary_emotion\": \"joy|sadness|anger|anxiety|fear|calm\",\n    \"emotion_vector\": {\"joy\": 0.8, \"sadness\": 0.1, ...},\n    \"intensity\": 0.8,\n    \"risk_flags\": [{\"type\": \"suicide\", \"severity\": \"high\"}],\n    \"keywords\": [\"关键词1\", \"关键词2\"]\n}"
                },
                {"role": "user", "content": text}
            ],
            "temperature": 0.3,
            "response_format": {"type": "json_object"}
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.post(
                self.doubao_config["endpoint"],
                headers=headers,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=5)
            ) as resp:
                if resp.status != 200:
                    raise Exception(f"API错误: {resp.status}")
                
                data = await resp.json()
                content = data["choices"][0]["message"]["content"]
                result = json.loads(content)
                result["source"] = "doubao_api"
                return result
    
    def _rule_analysis(self, text: str) -> Dict[str, Any]:
        """基于规则的情感分析"""
        # 词库
        lexicon = {
            "joy": ["开心", "快乐", "高兴", "好", "喜欢", "笑", "幸福"],
            "sadness": ["难过", "伤心", "哭", "失望", "失败", "痛苦", "沮丧"],
            "anger": ["生气", "愤怒", "恨", "讨厌", "烦", "烦躁"],
            "anxiety": ["焦虑", "担心", "紧张", "压力", "压抑", "不安"],
            "fear": ["害怕", "怕", "恐惧", "担心"],
            "calm": ["平静", "放松", "舒服", "安心", "平和"]
        }
        
        # 统计匹配
        scores = {k: 0 for k in lexicon.keys()}
        for emotion, words in lexicon.items():
            for word in words:
                if word in text:
                    scores[emotion] += 0.3
        
        # 归一化
        total = sum(scores.values()) or 1
        scores = {k: v/total for k, v in scores.items()}
        
        # 默认中性
        if max(scores.values()) < 0.1:
            scores["neutral"] = 0.5
        
        dominant = max(scores, key=scores.get)
        
        return {
            "primary_emotion": dominant,
            "emotion_vector": scores,
            "intensity": scores[dominant],
            "confidence": 0.6,
            "keywords": [],
            "risk_flags": self._detect_risks(text),
            "source": "rule_based"
        }
    
    def _detect_risks(self, text: str) -> List[Dict]:
        """风险检测"""
        risks = []
        risk_patterns = {
            "suicide": ["自杀", "想死", "活不下去", "结束生命", "活着没意义", "去死"],
            "self_harm": ["自残", "伤害", "伤害自己", "割腕", "伤害自己"],
            "isolation": ["没有朋友", "孤独", "孤单", "没有社交"],
            "hopeless": ["没希望", "对未来绝望", "无法改变", "完了"]
        }
        
        text_lower = text.lower()
        for risk_type, patterns in risk_patterns.items():
            for pattern in patterns:
                if pattern in text_lower:
                    risks.append({
                        "type": risk_type,
                        "keyword": pattern,
                        "severity": "high" if risk_type in ["suicide", "self_harm"] else "medium"
                    })
        
        return risks
    
    def _extract_keywords(self, text: str, emotions: Dict) -> List[str]:
        """提取关键词"""
        # 简化实现，实际可使用更复杂的NLP技术
        keywords = []
        for emotion, score in emotions.items():
            if score > 0.3:
                keywords.append(emotion)
        return keywords[:3]