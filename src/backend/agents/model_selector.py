"""
模型选择器 ModelSelector
支持快速模式/精准模式切换，模型性能评估
"""
import time
import json
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import requests

from src.backend.core.config import settings


class ModelMode(Enum):
    """模型模式"""
    FAST = "fast"           # 快速模式 - 7B模型
    PRECISE = "precise"     # 精准模式 - 14B模型


class ModelStatus(Enum):
    """模型状态"""
    AVAILABLE = "available"     # 可用
    UNAVAILABLE = "unavailable" # 不可用
    LOADING = "loading"         # 加载中
    ERROR = "error"             # 错误


@dataclass
class ModelConfig:
    """模型配置"""
    mode: ModelMode
    model_name: str
    description: str
    parameters: str
    context_length: int
    gpu_memory_required: str
    cpu_memory_required: str
    avg_response_time: float      # 平均响应时间(秒)
    accuracy_score: float         # 精度评分(0-1)
    suitable_scenarios: List[str]
    status: ModelStatus = ModelStatus.AVAILABLE


@dataclass
class ModelPerformance:
    """模型性能指标"""
    model_mode: str
    timestamp: str
    response_time_ms: int
    token_count: int
    tokens_per_second: float
    memory_usage_mb: float
    cpu_usage_percent: float
    gpu_usage_percent: Optional[float]


@dataclass
class ModelSelectionResult:
    """模型选择结果"""
    selected_mode: ModelMode
    model_config: ModelConfig
    performance_history: List[ModelPerformance]
    recommendation: str
    estimated_time_seconds: float


class ModelSelector:
    """
    模型选择器
    
    功能:
    1. 模型配置管理
    2. 模型性能评估
    3. 智能模型推荐
    4. 模型切换API
    """
    
    # 预定义模型配置
    MODEL_CONFIGS = {
        ModelMode.FAST: ModelConfig(
            mode=ModelMode.FAST,
            model_name="qwen2.5:7b",
            description="快速模式 - 轻量级模型，响应速度快",
            parameters="7B",
            context_length=32768,
            gpu_memory_required="8GB",
            cpu_memory_required="16GB",
            avg_response_time=2.5,
            accuracy_score=0.75,
            suitable_scenarios=[
                "快速预览",
                "演示展示",
                "简单查询",
                "初步分析"
            ]
        ),
        ModelMode.PRECISE: ModelConfig(
            mode=ModelMode.PRECISE,
            model_name="qwen2.5:14b",
            description="精准模式 - 大模型，分析深入准确",
            parameters="14B",
            context_length=32768,
            gpu_memory_required="16GB",
            cpu_memory_required="32GB",
            avg_response_time=8.0,
            accuracy_score=0.90,
            suitable_scenarios=[
                "深度分析",
                "正式报告",
                "复杂推理",
                "投资决策"
            ]
        )
    }
    
    # 性能阈值
    PERFORMANCE_THRESHOLDS = {
        "response_time_fast": 5.0,      # 快速响应阈值(秒)
        "response_time_slow": 15.0,     # 慢响应阈值(秒)
        "memory_warning": 80.0,         # 内存警告阈值(%)
        "accuracy_minimum": 0.70        # 最低精度要求
    }
    
    def __init__(self):
        """初始化模型选择器"""
        self.current_mode: ModelMode = ModelMode.FAST
        self.performance_history: List[ModelPerformance] = []
        self.max_history_size = 100
        self._check_model_availability()

    def _fetch_installed_model_names(self) -> set[str]:
        response = requests.get(
            f"{settings.OLLAMA_BASE_URL}/api/tags",
            timeout=2.5,
        )
        response.raise_for_status()
        payload = response.json()
        models = payload.get("models", []) if isinstance(payload, dict) else []
        installed_names: set[str] = set()
        for model in models:
            if not isinstance(model, dict):
                continue
            name = str(model.get("name") or "").strip()
            if name:
                installed_names.add(name)
        return installed_names
    
    def _check_model_availability(self):
        """检查模型可用性"""
        try:
            installed_names = self._fetch_installed_model_names()
        except requests.exceptions.RequestException:
            for config in self.MODEL_CONFIGS.values():
                config.status = ModelStatus.ERROR
            return
        except Exception:
            for config in self.MODEL_CONFIGS.values():
                config.status = ModelStatus.ERROR
            return

        for config in self.MODEL_CONFIGS.values():
            config.status = (
                ModelStatus.AVAILABLE
                if config.model_name in installed_names
                else ModelStatus.UNAVAILABLE
            )

    def refresh_model_availability(self) -> None:
        self._check_model_availability()
    
    def get_available_models(self) -> List[Dict[str, Any]]:
        """
        获取可用模型列表
        
        Returns:
            可用模型配置列表
        """
        self.refresh_model_availability()
        models = []
        for mode, config in self.MODEL_CONFIGS.items():
            models.append({
                "id": mode.value,
                "name": config.model_name,
                "description": config.description,
                "parameters": config.parameters,
                "context_length": config.context_length,
                "gpu_memory": config.gpu_memory_required,
                "cpu_memory": config.cpu_memory_required,
                "avg_response_time": config.avg_response_time,
                "accuracy_score": config.accuracy_score,
                "suitable_scenarios": config.suitable_scenarios,
                "is_available": config.status == ModelStatus.AVAILABLE,
                "status": config.status.value
            })
        return models
    
    def get_model_config(self, mode: ModelMode) -> Optional[ModelConfig]:
        """
        获取指定模式的模型配置
        
        Args:
            mode: 模型模式
            
        Returns:
            模型配置，如果不存在返回None
        """
        return self.MODEL_CONFIGS.get(mode)
    
    def get_current_model(self) -> Dict[str, Any]:
        """
        获取当前使用的模型信息
        
        Returns:
            当前模型信息
        """
        self.refresh_model_availability()
        config = self.MODEL_CONFIGS[self.current_mode]
        return {
            "mode": self.current_mode.value,
            "model_name": config.model_name,
            "description": config.description,
            "status": config.status.value
        }
    
    def select_model(
        self,
        mode: ModelMode,
        force: bool = False
    ) -> Tuple[bool, str]:
        """
        选择模型模式
        
        Args:
            mode: 目标模型模式
            force: 是否强制切换，即使当前模型不可用
            
        Returns:
            (是否成功, 消息)
        """
        self.refresh_model_availability()
        config = self.MODEL_CONFIGS.get(mode)
        
        if not config:
            return False, f"未知的模型模式: {mode}"
        
        if config.status != ModelStatus.AVAILABLE and not force:
            return False, f"模型 {config.model_name} 当前不可用"
        
        old_mode = self.current_mode
        self.current_mode = mode
        
        # 更新全局配置
        settings.OLLAMA_MODEL = config.model_name
        
        return True, f"模型已从 {old_mode.value} 切换到 {mode.value}"
    
    def recommend_model(
        self,
        query_complexity: str = "medium",
        time_constraint: Optional[int] = None,
        accuracy_requirement: Optional[float] = None
    ) -> ModelSelectionResult:
        """
        智能推荐模型
        
        Args:
            query_complexity: 查询复杂度 (simple/medium/complex)
            time_constraint: 时间约束(秒)，None表示无约束
            accuracy_requirement: 精度要求(0-1)，None表示默认
            
        Returns:
            模型选择结果
        """
        fast_config = self.MODEL_CONFIGS[ModelMode.FAST]
        precise_config = self.MODEL_CONFIGS[ModelMode.PRECISE]
        
        # 默认推荐快速模式
        recommended_mode = ModelMode.FAST
        recommendation = "推荐使用快速模式，适合快速预览"
        
        # 根据复杂度判断
        if query_complexity == "complex":
            recommended_mode = ModelMode.PRECISE
            recommendation = "查询复杂，推荐使用精准模式进行深入分析"
        
        # 根据时间约束判断
        if time_constraint is not None:
            if time_constraint < fast_config.avg_response_time * 1.5:
                recommended_mode = ModelMode.FAST
                recommendation = f"时间约束较紧({time_constraint}秒)，使用快速模式"
            elif time_constraint > precise_config.avg_response_time * 2:
                recommended_mode = ModelMode.PRECISE
                recommendation = "时间充足，可使用精准模式获得更好结果"
        
        # 根据精度要求判断
        if accuracy_requirement is not None:
            if accuracy_requirement > fast_config.accuracy_score:
                recommended_mode = ModelMode.PRECISE
                recommendation = f"精度要求高({accuracy_requirement:.0%})，使用精准模式"
        
        # 获取历史性能
        recent_history = self._get_recent_performance(recommended_mode)
        
        # 估算时间
        config = self.MODEL_CONFIGS[recommended_mode]
        if recent_history:
            avg_time = sum(p.response_time_ms for p in recent_history) / len(recent_history) / 1000
        else:
            avg_time = config.avg_response_time
        
        return ModelSelectionResult(
            selected_mode=recommended_mode,
            model_config=config,
            performance_history=recent_history,
            recommendation=recommendation,
            estimated_time_seconds=avg_time
        )
    
    def record_performance(
        self,
        mode: ModelMode,
        response_time_ms: int,
        token_count: int,
        memory_usage_mb: float,
        cpu_usage_percent: float,
        gpu_usage_percent: Optional[float] = None
    ):
        """
        记录模型性能指标
        
        Args:
            mode: 模型模式
            response_time_ms: 响应时间(毫秒)
            token_count: Token数量
            memory_usage_mb: 内存使用(MB)
            cpu_usage_percent: CPU使用率(%)
            gpu_usage_percent: GPU使用率(%)，可选
        """
        # 计算tokens/s
        tokens_per_second = (token_count / (response_time_ms / 1000)) if response_time_ms > 0 else 0
        
        performance = ModelPerformance(
            model_mode=mode.value,
            timestamp=datetime.now().isoformat(),
            response_time_ms=response_time_ms,
            token_count=token_count,
            tokens_per_second=tokens_per_second,
            memory_usage_mb=memory_usage_mb,
            cpu_usage_percent=cpu_usage_percent,
            gpu_usage_percent=gpu_usage_percent
        )
        
        self.performance_history.append(performance)
        
        # 限制历史记录大小
        if len(self.performance_history) > self.max_history_size:
            self.performance_history = self.performance_history[-self.max_history_size:]
    
    def _get_recent_performance(
        self,
        mode: ModelMode,
        limit: int = 10
    ) -> List[ModelPerformance]:
        """获取最近的性能记录"""
        mode_history = [
            p for p in self.performance_history
            if p.model_mode == mode.value
        ]
        return mode_history[-limit:]
    
    def get_performance_stats(
        self,
        mode: Optional[ModelMode] = None
    ) -> Dict[str, Any]:
        """
        获取性能统计
        
        Args:
            mode: 指定模式，None表示所有模式
            
        Returns:
            性能统计数据
        """
        if mode:
            history = self._get_recent_performance(mode, limit=100)
            mode_name = mode.value
        else:
            history = self.performance_history
            mode_name = "all"
        
        if not history:
            return {
                "mode": mode_name,
                "count": 0,
                "message": "暂无性能数据"
            }
        
        response_times = [p.response_time_ms for p in history]
        token_counts = [p.token_count for p in history]
        tokens_per_second = [p.tokens_per_second for p in history]
        
        import numpy as np
        
        return {
            "mode": mode_name,
            "count": len(history),
            "response_time": {
                "avg_ms": round(np.mean(response_times), 2),
                "min_ms": round(np.min(response_times), 2),
                "max_ms": round(np.max(response_times), 2),
                "p95_ms": round(np.percentile(response_times, 95), 2)
            },
            "token_count": {
                "avg": round(np.mean(token_counts), 2),
                "min": int(np.min(token_counts)),
                "max": int(np.max(token_counts))
            },
            "tokens_per_second": {
                "avg": round(np.mean(tokens_per_second), 2),
                "min": round(np.min(tokens_per_second), 2),
                "max": round(np.max(tokens_per_second), 2)
            }
        }
    
    def compare_models(self) -> Dict[str, Any]:
        """
        对比两种模型的性能
        
        Returns:
            对比结果
        """
        fast_stats = self.get_performance_stats(ModelMode.FAST)
        precise_stats = self.get_performance_stats(ModelMode.PRECISE)
        
        fast_config = self.MODEL_CONFIGS[ModelMode.FAST]
        precise_config = self.MODEL_CONFIGS[ModelMode.PRECISE]
        
        comparison = {
            "fast_mode": {
                "model_name": fast_config.model_name,
                "avg_response_time": fast_config.avg_response_time,
                "accuracy_score": fast_config.accuracy_score,
                "actual_performance": fast_stats if fast_stats.get("count", 0) > 0 else None
            },
            "precise_mode": {
                "model_name": precise_config.model_name,
                "avg_response_time": precise_config.avg_response_time,
                "accuracy_score": precise_config.accuracy_score,
                "actual_performance": precise_stats if precise_stats.get("count", 0) > 0 else None
            },
            "comparison": {
                "speed_ratio": round(precise_config.avg_response_time / fast_config.avg_response_time, 2),
                "accuracy_diff": round(precise_config.accuracy_score - fast_config.accuracy_score, 2),
                "recommendation": "快速模式适合快速预览，精准模式适合深度分析"
            }
        }
        
        return comparison
    
    def validate_model_selection(
        self,
        mode: ModelMode,
        available_memory_gb: float,
        available_gpu_memory_gb: Optional[float] = None
    ) -> Tuple[bool, List[str]]:
        """
        验证模型选择是否可行
        
        Args:
            mode: 模型模式
            available_memory_gb: 可用内存(GB)
            available_gpu_memory_gb: 可用GPU内存(GB)，可选
            
        Returns:
            (是否可行, 警告信息列表)
        """
        config = self.MODEL_CONFIGS.get(mode)
        if not config:
            return False, ["未知的模型模式"]
        
        warnings = []
        
        # 解析内存需求
        cpu_memory_required = int(config.cpu_memory_required.replace("GB", ""))
        if available_memory_gb < cpu_memory_required * 0.8:
            warnings.append(f"内存可能不足，建议至少 {config.cpu_memory_required}")
        
        # 检查GPU内存
        if available_gpu_memory_gb is not None:
            gpu_memory_required = int(config.gpu_memory_required.replace("GB", ""))
            if available_gpu_memory_gb < gpu_memory_required * 0.8:
                warnings.append(f"GPU内存可能不足，建议至少 {config.gpu_memory_required}")
        
        return len(warnings) == 0, warnings
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "current_mode": self.current_mode.value,
            "available_models": self.get_available_models(),
            "performance_stats": self.get_performance_stats(),
            "model_comparison": self.compare_models()
        }


# 便捷函数
def create_model_selector() -> ModelSelector:
    """创建模型选择器实例"""
    return ModelSelector()


def get_recommended_model(
    query_complexity: str = "medium",
    time_constraint: Optional[int] = None
) -> str:
    """便捷函数：获取推荐的模型模式"""
    selector = ModelSelector()
    result = selector.recommend_model(
        query_complexity=query_complexity,
        time_constraint=time_constraint
    )
    return result.selected_mode.value


def switch_model(mode: str) -> Tuple[bool, str]:
    """便捷函数：切换模型"""
    selector = ModelSelector()
    try:
        model_mode = ModelMode(mode)
        return selector.select_model(model_mode)
    except ValueError:
        return False, f"无效的模型模式: {mode}"
