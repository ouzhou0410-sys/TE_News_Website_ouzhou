"""
文件处理工具模块
"""
import os
import json
from typing import List, Optional, Tuple
from workflow_utils.logger import logger
from config.settings import config


def extract_category_from_filename(filename: str) -> Optional[str]:
    """
    从文件名提取分类
    
    Args:
        filename: 文件名，格式如 "tier1_2024-01-01.json" 或 "政策类_2024-01-01.json"
        
    Returns:
        分类名称，如果无法提取则返回None
    """
    try:
        # 策略1: 先尝试直接匹配（适用于简单分类名如"政策类"）
        for category in config.CATEGORY_PROMPT_MAP.keys():
            # 将分类名中的非法字符替换为_
            import re
            safe_category = re.sub(r'[<>:"/\\|?*]', '_', category)
            if filename.startswith(safe_category + '_'):
                return category  # 返回原始分类名（用于查找提示词）
        
        # 策略2: 兼容旧格式（下划线分割）
        category = filename.split('_')[0]
        if category in config.CATEGORY_PROMPT_MAP:
            return category
        
        logger.warning(f"未知分类: {filename}")
        return None
    except Exception as e:
        logger.error(f"提取分类失败: {filename}, 错误: {e}")
        return None


def load_prompt_for_category(category: str) -> Optional[str]:
    """
    加载指定分类的提示词
    
    Args:
        category: 分类名称
        
    Returns:
        提示词内容，如果加载失败则返回None
    """
    prompt_file = config.CATEGORY_PROMPT_MAP.get(category)
    if not prompt_file:
        logger.error(f"未找到分类 {category} 的提示词配置")
        return None
    
    try:
        with open(prompt_file, 'r', encoding='utf-8') as f:
            prompt = f.read().strip()
        logger.debug(f"成功加载分类 '{category}' 的提示词")
        return prompt
    except Exception as e:
        logger.error(f"加载提示词失败: {prompt_file}, 错误: {e}")
        return None


def read_json_file(file_path: str) -> Optional[dict]:
    """
    读取JSON文件
    
    Args:
        file_path: 文件路径
        
    Returns:
        JSON数据，如果读取失败则返回None
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        logger.debug(f"成功读取文件: {file_path}")
        return data
    except Exception as e:
        logger.error(f"读取文件失败: {file_path}, 错误: {e}")
        return None


def get_new_files_in_output() -> List[str]:
    """
    获取output文件夹中的所有JSON文件
    
    Returns:
        文件路径列表
    """
    output_dir = config.OUTPUT_FOLDER
    
    if not os.path.exists(output_dir):
        logger.warning(f"输出目录不存在: {output_dir}")
        return []
    
    files = []
    for filename in os.listdir(output_dir):
        if filename.endswith('.json'):
            file_path = os.path.join(output_dir, filename)
            files.append(file_path)
    
    logger.info(f"发现 {len(files)} 个JSON文件")
    return files


def match_prompts_to_files(file_paths: List[str]) -> List[Tuple[str, str]]:
    """
    为文件匹配对应的提示词
    
    Args:
        file_paths: 文件路径列表
        
    Returns:
        [(文件路径, 提示词)] 元组列表
    """
    file_prompt_pairs = []
    
    for file_path in file_paths:
        filename = os.path.basename(file_path)
        category = extract_category_from_filename(filename)
        
        if category:
            prompt = load_prompt_for_category(category)
            if prompt:
                file_prompt_pairs.append((file_path, prompt))
            else:
                logger.warning(f"跳过文件（无提示词）: {file_path}")
        else:
            logger.warning(f"跳过文件（无法识别分类）: {file_path}")
    
    logger.info(f"成功匹配 {len(file_prompt_pairs)} 个文件的提示词")
    return file_prompt_pairs


def cleanup_files(file_paths: List[str]):
    """
    清理指定的文件
    
    Args:
        file_paths: 要删除的文件路径列表
    """
    success_count = 0
    fail_count = 0
    
    for file_path in file_paths:
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
                logger.info(f"已删除文件: {file_path}")
                success_count += 1
            else:
                logger.warning(f"文件不存在: {file_path}")
        except Exception as e:
            logger.error(f"删除文件失败 {file_path}: {e}")
            fail_count += 1
    
    logger.info(f"文件清理完成: 成功 {success_count} 个, 失败 {fail_count} 个")
