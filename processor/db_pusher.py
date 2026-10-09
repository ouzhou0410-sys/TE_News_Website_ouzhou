"""
数据库推送模块 - 按分类异步推送到外部数据库
"""
import asyncio
import aiohttp
import json
import os
try:
    import json5  # 用于解析非标准 JSON
    HAS_JSON5 = True
except ImportError:
    HAS_JSON5 = False
from typing import List, Dict
from workflow_utils.logger import logger
from config.settings import config


def _strip_markdown_code_fence(content: str) -> str:
    """移除包裹 AI JSON 响应的 Markdown 代码围栏。"""
    cleaned = content.strip().lstrip("\ufeff")
    lines = cleaned.splitlines()

    opening_index = next(
        (index for index, line in enumerate(lines) if line.strip().startswith("```")),
        None,
    )
    if opening_index is not None:
        closing_index = next(
            (
                index
                for index in range(len(lines) - 1, opening_index, -1)
                if lines[index].strip() == "```"
            ),
            None,
        )

        end_index = closing_index if closing_index is not None else len(lines)
        cleaned = "\n".join(lines[opening_index + 1:end_index]).strip()

    return cleaned


class DatabasePusher:
    """数据库推送器 - 支持按分类分别推送"""
    
    def __init__(self):
        self.timeout = config.REQUEST_TIMEOUT
        
        # 分类到接口配置的映射
        # url 和 api_key 从 .env / GitHub Secrets 读取（DB_ENDPOINT、DB_API_KEY）
        self.category_endpoints = {
            "tier1": {
                "url": config.DB_ENDPOINT,
                "api_key": config.DB_API_KEY,
                "header_name": "x-api-key"
            },
            "competitor": {
                "url": os.getenv("COMPETITOR_DB_ENDPOINT", config.DB_ENDPOINT),
                "api_key": os.getenv("COMPETITOR_DB_API_KEY", config.DB_API_KEY),
                "header_name": "x-api-key"
            },
            "technique": {
                "url": os.getenv("TECHNIQUE_DB_ENDPOINT"),
                "api_key": os.getenv("TECHNIQUE_DB_API_KEY"),
                "header_name": "x-api-key",
                "required": True  # 标记为必需配置
            },
            "commodities": {
                "url": os.getenv("COMMODITIES_DB_ENDPOINT", config.DB_ENDPOINT),
                "api_key": os.getenv("COMMODITIES_DB_API_KEY", config.DB_API_KEY),
                "header_name": "x-api-key"
            },
            "exchange": {
                "url": os.getenv("EXCHANGE_DB_ENDPOINT"),
                "api_key": os.getenv("EXCHANGE_DB_API_KEY"),
                "header_name": "x-api-key",
                "required": True  # 标记为必需配置
            },
            "retail": {
                "url": os.getenv("RETAIL_DB_ENDPOINT"),
                "api_key": os.getenv("RETAIL_DB_API_KEY"),
                "header_name": "x-api-key",
                "required": True  # 标记为必需配置
            },
            "policy": {
                "url": os.getenv("POLICY_DB_ENDPOINT"),
                "api_key": os.getenv("POLICY_DB_API_KEY"),
                "header_name": "x-api-key",
                "required": True  # 标记为必需配置
            },
            "domestic_policy": {
                "url": os.getenv("POLICY_DB_ENDPOINT"),
                "api_key": os.getenv("POLICY_DB_API_KEY"),
                "header_name": "x-api-key",
                "required": True  # 使用 policy 的参数
            }
            # 其他分类可以在这里添加配置
            # "市场类": {
            #     "url": "...",     # 也可以用独立的地址
            #     "api_key": "...",
            #     "header_name": "..."
            # }
        }
        
    async def push_tier1_summaries(self, summaries: List[Dict]) -> List[Dict]:
        """
        推送tier1类总结
        
        Args:
            summaries: 总结数据列表（已经是JSON数组格式的字符串）
            
        Returns:
            推送结果列表
        """
        category = "tier1"
        if category not in self.category_endpoints:
            logger.error(f"未配置分类 '{category}' 的数据库接口")
            return []
        
        endpoint_config = self.category_endpoints[category]
        
        # 检查必需配置
        if not endpoint_config.get("url") or not endpoint_config.get("api_key"):
            error_msg = f"❌ 错误：分类 '{category}' 未配置数据库接口！请在 .env 文件中设置 DB_ENDPOINT 和 DB_API_KEY"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        # 过滤出该分类的成功总结
        tier1_summaries = [
            s for s in summaries 
            if s.get('status') == 'success' and category in s.get('file_path', '')
        ]
        
        if not tier1_summaries:
            logger.info(f"没有需要推送的 {category} 总结")
            return []
        
        logger.info(f"开始推送 {len(tier1_summaries)} 个 {category} 总结到数据库")
        
        # 并发推送所有该分类的总结
        tasks = []
        for summary in tier1_summaries:
            task = self._push_single_to_tier1(summary, endpoint_config)
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 处理结果
        push_results = []
        success_count = 0
        fail_count = 0
        
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"推送任务异常: {result}")
                push_results.append({
                    "file_path": tier1_summaries[i].get("file_path", ""),
                    "category": category,
                    "status": "failed",
                    "error": str(result)
                })
                fail_count += 1
            else:
                push_results.append(result)
                if result['status'] == 'success':
                    success_count += 1
                else:
                    fail_count += 1
        
        logger.info(f"{category} 推送完成: 成功 {success_count} 个, 失败 {fail_count} 个")
        
        return push_results
    
    async def _push_single_to_tier1(self, summary_data: Dict, endpoint_config: Dict) -> Dict:
        """
        推送单个Tier1总结
        
        Args:
            summary_data: 总结数据
            endpoint_config: 接口配置
            
        Returns:
            推送结果
        """
        try:
            # summary已经是JSON字符串格式：[{"日期":"...","小分类":"出海","总结":"..."}]
            summary_json_str = summary_data.get("summary", "")
            
            # 调试：打印 AI 返回的原始内容和类型
            logger.info(f"AI返回内容的类型: {type(summary_json_str)}")
            logger.info(f"AI返回内容的前100个字符: {repr(summary_json_str[:100])}")
            logger.info(f"AI返回内容长度: {len(summary_json_str)}")
            
            # 验证JSON格式
            try:
                # 必须先移除外层 Markdown 围栏，再查找 JSON 起点；
                # 否则截取 '[' 后会遗留结尾的 ```，导致解析失败。
                cleaned_str = _strip_markdown_code_fence(summary_json_str)
                
                # 查找 JSON 数组或对象的起始位置
                json_start = -1
                for i, char in enumerate(cleaned_str):
                    if char == '[' or char == '{':
                        json_start = i
                        break
                
                if json_start > 0:
                    logger.warning(f"检测到 JSON 前有 {json_start} 个非 JSON 字符，截取处理")
                    cleaned_str = cleaned_str[json_start:]
                elif json_start == -1:
                    logger.error("未找到 JSON 起始标记 ([ 或 {)")
                    logger.error(f"完整内容: {repr(summary_json_str[:200])}")
                    return {
                        "file_path": summary_data.get("file_path", ""),
                        "category": "tier1",
                        "status": "failed",
                        "error": "未找到 JSON 起始标记"
                    }
                
                # 尝试直接解析 JSON（不进行控制字符清理）
                summary_json = None
                try:
                    summary_json = json.loads(cleaned_str)
                except json.JSONDecodeError as e:
                    logger.warning(f"Tier1 标准 JSON 解析失败: {e}")
                    # 如果失败，尝试使用 json5（可以处理非标准 JSON）
                    if HAS_JSON5:
                        try:
                            logger.info("尝试使用 json5 解析...")
                            summary_json = json5.loads(cleaned_str)
                            logger.info("✅ 使用 json5 成功解析非标准 JSON")
                        except Exception as json5_error:
                            logger.error(f"json5 也失败了: {json5_error}")
                            logger.error(f"AI返回的原始内容（repr）: {repr(summary_json_str[:300])}")
                            return {
                                "file_path": summary_data.get("file_path", ""),
                                "category": "tier1",
                                "status": "failed",
                                "error": f"JSON解析失败（标准+json5）: {str(e)}"
                            }
                    else:
                        logger.error(f"Tier1总结JSON解析失败: {e}")
                        logger.error(f"AI返回的原始内容（repr）: {repr(summary_json_str[:300])}")
                        return {
                            "file_path": summary_data.get("file_path", ""),
                            "category": "tier1",
                            "status": "failed",
                            "error": f"JSON解析失败: {str(e)}"
                        }
                if not isinstance(summary_json, list):
                    logger.error(f"Tier1总结格式错误，期望数组，实际类型: {type(summary_json).__name__}")
                    logger.error(f"原始内容: {summary_json_str[:200]}")
                    return {
                        "file_path": summary_data.get("file_path", ""),
                        "category": "tier1",
                        "status": "failed",
                        "error": f"JSON格式错误，期望数组，实际类型: {type(summary_json).__name__}"
                    }
                
                # 检查数组是否为空
                if len(summary_json) == 0:
                    logger.warning(f"Tier1总结数组为空，跳过推送: {summary_data.get('file_path', '')}")
                    return {
                        "file_path": summary_data.get("file_path", ""),
                        "category": "tier1",
                        "status": "skipped",
                        "error": "数据为空，无需推送"
                    }
                
                # ✅ 重要：将解析后的对象重新序列化为标准 JSON 字符串
                # 这样可以确保所有特殊字符都被正确转义
                
                # 🔧 字段名修正：将 AI 可能输出的英文字段名转换为中文
                field_mapping = {
                    "title": "标题",
                    "date": "日期",
                    "category": "分类",
                    "summary": "摘要",
                    "content": "摘要",
                    "url": "url",  # url 保持不变
                    "link": "url"
                }
                
                corrected_count = 0
                for item in summary_json:
                    if isinstance(item, dict):
                        keys_to_update = []
                        for key in item.keys():
                            if key in field_mapping and key != field_mapping[key]:
                                keys_to_update.append(key)
                        
                        for old_key in keys_to_update:
                            new_key = field_mapping[old_key]
                            if new_key not in item:  # 避免覆盖已存在的正确字段
                                item[new_key] = item.pop(old_key)
                                corrected_count += 1
                                logger.warning(f"⚠️ 字段名修正: '{old_key}' -> '{new_key}'")
                
                if corrected_count > 0:
                    logger.info(f"✅ 共修正 {corrected_count} 个字段名")
                
                summary_json_str = json.dumps(summary_json, ensure_ascii=False)
                logger.info(f"✅ JSON 解析成功，包含 {len(summary_json)} 条记录")
                logger.debug(f"重新序列化后的内容: {summary_json_str[:200]}...")
            except json.JSONDecodeError as e:
                logger.error(f"Tier1总结JSON解析失败: {e}")
                logger.error(f"AI返回的原始内容: {summary_json_str[:500]}")
                return {
                    "file_path": summary_data.get("file_path", ""),
                    "category": "tier1",
                    "status": "failed",
                    "error": f"JSON解析失败: {str(e)}"
                }
            
            # 构建请求
            headers = {
                "Content-Type": "application/json",
                endpoint_config["header_name"]: endpoint_config["api_key"]
            }
            
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            
            file_path = summary_data.get("file_path", "")
            logger.info(f"推送到数据库: {file_path}")
            logger.debug(f"请求数据: {summary_json_str[:200]}...")
            
            async with aiohttp.ClientSession(timeout=timeout, trust_env=True) as session:
                async with session.post(
                    endpoint_config["url"], 
                    headers=headers, 
                    data=summary_json_str.encode('utf-8')  # 直接发送JSON字符串
                ) as response:
                    if response.status in [200, 201]:
                        result = await response.json() if response.text else {}
                        logger.info(f"✅ 推送成功: {file_path}")
                        return {
                            "file_path": file_path,
                            "category": "tier1",
                            "status": "success",
                            "response": result
                        }
                    else:
                        error_text = await response.text()
                        logger.error(f"推送失败: {response.status}, {error_text}")
                        return {
                            "file_path": file_path,
                            "category": "tier1",
                            "status": "failed",
                            "error": f"HTTP {response.status}: {error_text}"
                        }
                        
        except Exception as e:
            logger.error(f"推送异常: {summary_data.get('file_path')}, 错误: {e}", exc_info=True)
            return {
                "file_path": summary_data.get("file_path", ""),
                "category": "tier1",
                "status": "failed",
                "error": str(e)
            }
    
    async def push_competitor_summaries(self, summaries: List[Dict]) -> List[Dict]:
        """
        推送competitor类总结
        
        Args:
            summaries: 总结数据列表（已经是JSON数组格式的字符串）
            
        Returns:
            推送结果列表
        """
        category = "competitor"
        if category not in self.category_endpoints:
            logger.error(f"未配置分类 '{category}' 的数据库接口")
            return []
        
        endpoint_config = self.category_endpoints[category]
        
        # 检查必需配置
        if not endpoint_config.get("url") or not endpoint_config.get("api_key"):
            error_msg = f"❌ 错误：分类 '{category}' 未配置数据库接口！请在 .env 文件中设置 COMPETITOR_DB_ENDPOINT 和 COMPETITOR_DB_API_KEY"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        # 过滤出该分类的成功总结
        competitor_summaries = [
            s for s in summaries 
            if s.get('status') == 'success' and category in s.get('file_path', '')
        ]
        
        if not competitor_summaries:
            logger.info(f"没有需要推送的 {category} 总结")
            return []
        
        logger.info(f"开始推送 {len(competitor_summaries)} 个 {category} 总结到数据库")
        
        # 并发推送所有该分类的总结
        tasks = []
        for summary in competitor_summaries:
            task = self._push_single_to_competitor(summary, endpoint_config)
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 处理结果
        push_results = []
        success_count = 0
        fail_count = 0
        
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"推送任务异常: {result}")
                push_results.append({
                    "file_path": competitor_summaries[i].get("file_path", ""),
                    "category": category,
                    "status": "failed",
                    "error": str(result)
                })
                fail_count += 1
            else:
                push_results.append(result)
                if result['status'] == 'success':
                    success_count += 1
                else:
                    fail_count += 1
        
        logger.info(f"{category} 推送完成: 成功 {success_count} 个, 失败 {fail_count} 个")
        
        return push_results
    
    async def _push_single_to_competitor(self, summary_data: Dict, endpoint_config: Dict) -> Dict:
        """
        推送单个competitor总结
        
        Args:
            summary_data: 总结数据
            endpoint_config: 接口配置
            
        Returns:
            推送结果
        """
        try:
            # summary已经是JSON字符串格式：[{"日期":"...","小分类":"定点/订单","总结":"..."}]
            summary_json_str = summary_data.get("summary", "")
            
            # 调试：打印 AI 返回的原始内容和类型
            logger.info(f"AI返回内容的类型: {type(summary_json_str)}")
            logger.info(f"AI返回内容的前100个字符: {repr(summary_json_str[:100])}")
            logger.info(f"AI返回内容长度: {len(summary_json_str)}")
            
            # 验证JSON格式
            try:
                cleaned_str = _strip_markdown_code_fence(summary_json_str)
                
                # 查找 JSON 数组或对象的起始位置
                json_start = -1
                for i, char in enumerate(cleaned_str):
                    if char == '[' or char == '{':
                        json_start = i
                        break
                
                if json_start > 0:
                    logger.warning(f"检测到 JSON 前有 {json_start} 个非 JSON 字符，截取处理")
                    cleaned_str = cleaned_str[json_start:]
                elif json_start == -1:
                    logger.error("未找到 JSON 起始标记 ([ 或 {)")
                    logger.error(f"完整内容: {repr(summary_json_str[:200])}")
                    return {
                        "file_path": summary_data.get("file_path", ""),
                        "category": "competitor",
                        "status": "failed",
                        "error": "未找到 JSON 起始标记"
                    }
                
                # 尝试直接解析 JSON（不进行控制字符清理）
                summary_json = None
                try:
                    summary_json = json.loads(cleaned_str)
                except json.JSONDecodeError as e:
                    logger.warning(f"Competitor 标准 JSON 解析失败: {e}")
                    # 如果失败，尝试使用 json5（可以处理非标准 JSON）
                    if HAS_JSON5:
                        try:
                            logger.info("尝试使用 json5 解析...")
                            summary_json = json5.loads(cleaned_str)
                            logger.info("✅ 使用 json5 成功解析非标准 JSON")
                        except Exception as json5_error:
                            logger.error(f"json5 也失败了: {json5_error}")
                            logger.error(f"AI返回的原始内容（repr）: {repr(summary_json_str[:300])}")
                            return {
                                "file_path": summary_data.get("file_path", ""),
                                "category": "competitor",
                                "status": "failed",
                                "error": f"JSON解析失败（标准+json5）: {str(e)}"
                            }
                    else:
                        logger.error(f"Competitor总结JSON解析失败: {e}")
                        logger.error(f"AI返回的原始内容（repr）: {repr(summary_json_str[:300])}")
                        return {
                            "file_path": summary_data.get("file_path", ""),
                            "category": "competitor",
                            "status": "failed",
                            "error": f"JSON解析失败: {str(e)}"
                        }
                if not isinstance(summary_json, list):
                    logger.error(f"Competitor总结格式错误，期望数组，实际类型: {type(summary_json).__name__}")
                    logger.error(f"原始内容: {summary_json_str[:200]}")
                    return {
                        "file_path": summary_data.get("file_path", ""),
                        "category": "competitor",
                        "status": "failed",
                        "error": f"JSON格式错误，期望数组，实际类型: {type(summary_json).__name__}"
                    }
                
                # 检查数组是否为空
                if len(summary_json) == 0:
                    logger.warning(f"Competitor总结数组为空，跳过推送: {summary_data.get('file_path', '')}")
                    return {
                        "file_path": summary_data.get("file_path", ""),
                        "category": "competitor",
                        "status": "skipped",
                        "error": "数据为空，无需推送"
                    }
                
                # 🔧 字段名修正：将 AI 可能输出的英文字段名转换为中文
                field_mapping = {
                    "title": "标题",
                    "date": "日期",
                    "category": "分类",
                    "summary": "摘要",
                    "content": "摘要",
                    "url": "url",
                    "link": "url"
                }
                
                corrected_count = 0
                for item in summary_json:
                    if isinstance(item, dict):
                        keys_to_update = []
                        for key in item.keys():
                            if key in field_mapping and key != field_mapping[key]:
                                keys_to_update.append(key)
                        
                        for old_key in keys_to_update:
                            new_key = field_mapping[old_key]
                            if new_key not in item:
                                item[new_key] = item.pop(old_key)
                                corrected_count += 1
                                logger.warning(f"⚠️ 字段名修正: '{old_key}' -> '{new_key}'")
                
                if corrected_count > 0:
                    logger.info(f"✅ 共修正 {corrected_count} 个字段名")
            except json.JSONDecodeError as e:
                logger.error(f"Competitor总结JSON解析失败: {e}")
                logger.error(f"AI返回的原始内容: {summary_json_str[:500]}")
                return {
                    "file_path": summary_data.get("file_path", ""),
                    "category": "competitor",
                    "status": "failed",
                    "error": f"JSON解析失败: {str(e)}"
                }
            
            # 构建请求
            headers = {
                "Content-Type": "application/json",
                endpoint_config["header_name"]: endpoint_config["api_key"]
            }
            
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            
            file_path = summary_data.get("file_path", "")
            logger.info(f"推送到数据库: {file_path}")
            logger.debug(f"请求数据: {summary_json_str[:200]}...")
            
            async with aiohttp.ClientSession(timeout=timeout, trust_env=True) as session:
                async with session.post(
                    endpoint_config["url"], 
                    headers=headers, 
                    data=summary_json_str.encode('utf-8')  # 直接发送JSON字符串
                ) as response:
                    if response.status in [200, 201]:
                        result = await response.json() if response.text else {}
                        logger.info(f"✅ 推送成功: {file_path}")
                        return {
                            "file_path": file_path,
                            "category": "competitor",
                            "status": "success",
                            "response": result
                        }
                    else:
                        error_text = await response.text()
                        logger.error(f"推送失败: {response.status}, {error_text}")
                        return {
                            "file_path": file_path,
                            "category": "competitor",
                            "status": "failed",
                            "error": f"HTTP {response.status}: {error_text}"
                        }
                        
        except Exception as e:
            logger.error(f"推送异常: {summary_data.get('file_path')}, 错误: {e}", exc_info=True)
            return {
                "file_path": summary_data.get("file_path", ""),
                "category": "competitor",
                "status": "failed",
                "error": str(e)
            }
    
    async def push_technique_summaries(self, summaries: List[Dict]) -> List[Dict]:
        """
        推送technique类总结
        
        Args:
            summaries: 总结数据列表（已经是JSON数组格式的字符串）
            
        Returns:
            推送结果列表
        """
        category = "technique"
        if category not in self.category_endpoints:
            logger.error(f"未配置分类 '{category}' 的数据库接口")
            return []
        
        endpoint_config = self.category_endpoints[category]
        
        # 检查必需配置
        if not endpoint_config.get("url") or not endpoint_config.get("api_key"):
            error_msg = f"❌ 错误：分类 '{category}' 未配置数据库接口！请在 .env 文件中设置 TECHNIQUE_DB_ENDPOINT 和 TECHNIQUE_DB_API_KEY"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        # 过滤出该分类的成功总结
        technique_summaries = [
            s for s in summaries 
            if s.get('status') == 'success' and category in s.get('file_path', '')
        ]
        
        if not technique_summaries:
            logger.info(f"没有需要推送的 {category} 总结")
            return []
        
        logger.info(f"开始推送 {len(technique_summaries)} 个 {category} 总结到数据库")
        
        # 并发推送所有该分类的总结
        tasks = []
        for summary in technique_summaries:
            task = self._push_single_to_technique(summary, endpoint_config)
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 处理结果
        push_results = []
        success_count = 0
        fail_count = 0
        
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"推送任务异常: {result}")
                push_results.append({
                    "file_path": technique_summaries[i].get("file_path", ""),
                    "category": category,
                    "status": "failed",
                    "error": str(result)
                })
                fail_count += 1
            else:
                push_results.append(result)
                if result['status'] == 'success':
                    success_count += 1
                else:
                    fail_count += 1
        
        logger.info(f"{category} 推送完成: 成功 {success_count} 个, 失败 {fail_count} 个")
        
        return push_results
    
    async def _push_single_to_technique(self, summary_data: Dict, endpoint_config: Dict) -> Dict:
        """
        推送单个technique总结
        
        Args:
            summary_data: 总结数据
            endpoint_config: 接口配置
            
        Returns:
            推送结果
        """
        try:
            # summary已经是JSON字符串格式：[{"日期":"...","小分类":"ADAS","标题":"...","URL":"..."}]
            summary_json_str = summary_data.get("summary", "")
            
            # 调试：打印 AI 返回的原始内容
            logger.info(f"AI返回的原始内容: {summary_json_str[:500]}")
            
            # 验证JSON格式
            try:
                # 先清理外层围栏，再处理可能存在的额外前缀。
                cleaned_str = _strip_markdown_code_fence(summary_json_str)
                
                # 如果内容不以 [ 或 { 开头，尝试找到第一个 JSON 数组或对象
                if not (cleaned_str.startswith('[') or cleaned_str.startswith('{')):
                    # 查找第一个 [ 或 {
                    bracket_pos = -1
                    brace_pos = -1
                    
                    try:
                        bracket_pos = cleaned_str.index('[')
                    except ValueError:
                        pass
                    
                    try:
                        brace_pos = cleaned_str.index('{')
                    except ValueError:
                        pass
                    
                    # 取最先出现的
                    if bracket_pos >= 0 and brace_pos >= 0:
                        start_pos = min(bracket_pos, brace_pos)
                    elif bracket_pos >= 0:
                        start_pos = bracket_pos
                    elif brace_pos >= 0:
                        start_pos = brace_pos
                    else:
                        logger.error(f"无法找到JSON起始位置: {cleaned_str[:200]}")
                        return {
                            "file_path": summary_data.get("file_path", ""),
                            "category": "technique",
                            "status": "failed",
                            "error": "无法找到JSON起始位置"
                        }
                    
                    cleaned_str = cleaned_str[start_pos:].strip()
                    logger.info(f"提取JSON内容，移除前缀文本")
                
                # 尝试解析 JSON
                summary_json = None
                
                try:
                    # 首先尝试标准 JSON 解析
                    summary_json = json.loads(cleaned_str)
                except json.JSONDecodeError as e:
                    # 如果失败，尝试使用 json5（可以处理非标准 JSON）
                    if HAS_JSON5:
                        try:
                            logger.warning(f"标准 JSON 解析失败，尝试使用 json5: {e}")
                            summary_json = json5.loads(cleaned_str)
                            logger.info("✅ 使用 json5 成功解析非标准 JSON")
                        except Exception as json5_error:
                            logger.error(f"json5 也失败了: {json5_error}")
                            logger.error(f"AI返回的原始内容: {summary_json_str[:500]}")
                            return {
                                "file_path": summary_data.get("file_path", ""),
                                "category": "technique",
                                "status": "failed",
                                "error": f"JSON解析失败（标准+json5）: {str(e)}"
                            }
                    else:
                        logger.error(f"Technique总结JSON解析失败: {e}")
                        logger.error(f"AI返回的原始内容: {summary_json_str[:500]}")
                        logger.error(f"\n可能的原因：")
                        logger.error(f"  1. 字符串值中包含未转义的控制字符（换行符、制表符等）")
                        logger.error(f"  2. 字符串值中包含未转义的双引号")
                        logger.error(f"  3. JSON 格式其他错误")
                        logger.error(f"\n建议：安装 json5 库 (pip install json5) 或在 AI prompt 中要求返回标准 JSON")
                        return {
                            "file_path": summary_data.get("file_path", ""),
                            "category": "technique",
                            "status": "failed",
                            "error": f"JSON解析失败: {str(e)}"
                        }
                if not isinstance(summary_json, list):
                    logger.error(f"Technique总结格式错误，期望数组，实际类型: {type(summary_json).__name__}")
                    logger.error(f"原始内容: {summary_json_str[:200]}")
                    return {
                        "file_path": summary_data.get("file_path", ""),
                        "category": "technique",
                        "status": "failed",
                        "error": f"JSON格式错误，期望数组，实际类型: {type(summary_json).__name__}"
                    }
                
                # 检查数组是否为空
                if len(summary_json) == 0:
                    logger.warning(f"Technique总结数组为空，跳过推送: {summary_data.get('file_path', '')}")
                    return {
                        "file_path": summary_data.get("file_path", ""),
                        "category": "technique",
                        "status": "skipped",
                        "error": "数据为空，无需推送"
                    }
                
                # 🔧 字段名修正：将 AI 可能输出的英文字段名转换为中文
                field_mapping = {
                    "title": "标题",
                    "date": "日期",
                    "category": "分类",
                    "summary": "摘要",
                    "content": "摘要",
                    "url": "url",
                    "link": "url"
                }
                
                corrected_count = 0
                for item in summary_json:
                    if isinstance(item, dict):
                        keys_to_update = []
                        for key in item.keys():
                            if key in field_mapping and key != field_mapping[key]:
                                keys_to_update.append(key)
                        
                        for old_key in keys_to_update:
                            new_key = field_mapping[old_key]
                            if new_key not in item:
                                item[new_key] = item.pop(old_key)
                                corrected_count += 1
                                logger.warning(f"⚠️ 字段名修正: '{old_key}' -> '{new_key}'")
                
                if corrected_count > 0:
                    logger.info(f"✅ 共修正 {corrected_count} 个字段名")
                
                # 分类值映射：将 AI 生成的分类值转换为 API 期望的格式
                category_mapping = {
                    "电池/充电": "电池充电",  # 移除斜杠
                    "电池充电": "电池充电",   # 保持不变
                    "ADAS": "ADAS",
                    "底盘系统": "底盘系统",
                    "光纤上车": "光纤上车"
                }
                
                for item in summary_json:
                    if "分类" in item:
                        original_category = item["分类"]
                        mapped_category = category_mapping.get(original_category, original_category)
                        if original_category != mapped_category:
                            logger.info(f"分类值映射: '{original_category}' -> '{mapped_category}'")
                        item["分类"] = mapped_category
            except json.JSONDecodeError as e:
                logger.error(f"Technique总结JSON解析失败: {e}")
                logger.error(f"AI返回的原始内容: {summary_json_str[:500]}")
                return {
                    "file_path": summary_data.get("file_path", ""),
                    "category": "technique",
                    "status": "failed",
                    "error": f"JSON解析失败: {str(e)}"
                }
            
            # 构建请求
            headers = {
                "Content-Type": "application/json",
                endpoint_config["header_name"]: endpoint_config["api_key"]
            }
            
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            
            file_path = summary_data.get("file_path", "")
            logger.info(f"推送到数据库: {file_path}")
            
            # 使用清理后的JSON数据（summary_json是Python对象）
            clean_json_str = json.dumps(summary_json, ensure_ascii=False)
            logger.debug(f"请求数据: {clean_json_str[:200]}...")
            
            async with aiohttp.ClientSession(timeout=timeout, trust_env=True) as session:
                async with session.post(
                    endpoint_config["url"], 
                    headers=headers, 
                    data=clean_json_str.encode('utf-8')  # 发送清理后的JSON字符串
                ) as response:
                    if response.status in [200, 201]:
                        result = await response.json() if response.text else {}
                        logger.info(f"✅ 推送成功: {file_path}")
                        return {
                            "file_path": file_path,
                            "category": "technique",
                            "status": "success",
                            "response": result
                        }
                    else:
                        error_text = await response.text()
                        logger.error(f"推送失败: {response.status}, {error_text}")
                        return {
                            "file_path": file_path,
                            "category": "technique",
                            "status": "failed",
                            "error": f"HTTP {response.status}: {error_text}"
                        }
                        
        except Exception as e:
            logger.error(f"推送异常: {summary_data.get('file_path')}, 错误: {e}", exc_info=True)
            return {
                "file_path": summary_data.get("file_path", ""),
                "category": "technique",
                "status": "failed",
                "error": str(e)
            }
    
    async def push_commodities_data(self, data: List[Dict]) -> Dict:
        """
        推送大宗商品价格数据（特殊格式，不需要AI总结）
        
        Args:
            data: 价格数据列表，格式如 [{"日期":"2026-06-05","铜":105398.33,"金":971.66,...}]
            
        Returns:
            推送结果
        """
        category = "commodities"
        if category not in self.category_endpoints:
            logger.error(f"未配置分类 '{category}' 的数据库接口")
            return {
                "category": category,
                "status": "failed",
                "error": f"未配置分类 '{category}' 的数据库接口"
            }
        
        endpoint_config = self.category_endpoints[category]
        
        # 检查必需配置
        if not endpoint_config.get("url") or not endpoint_config.get("api_key"):
            error_msg = f"❌ 错误：分类 '{category}' 未配置数据库接口！请在 .env 文件中设置 COMMODITIES_DB_ENDPOINT 和 COMMODITIES_DB_API_KEY"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        try:
            # 检查数据是否为空
            if not data:
                logger.warning("commodities 数据为空，跳过推送")
                return {
                    "category": category,
                    "status": "skipped",
                    "error": "数据为空，无需推送"
                }
            
            # 构建请求
            headers = {
                "Content-Type": "application/json",
                endpoint_config["header_name"]: endpoint_config["api_key"]
            }
            
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            
            # 将数据转换为JSON字符串
            data_json_str = json.dumps(data, ensure_ascii=False)
            
            logger.info(f"推送到数据库: {endpoint_config['url']}")
            logger.info(f"数据内容: {data_json_str}")
            
            async with aiohttp.ClientSession(timeout=timeout, trust_env=True) as session:
                async with session.post(
                    endpoint_config["url"],
                    headers=headers,
                    data=data_json_str.encode('utf-8')
                ) as response:
                    if response.status in [200, 201]:
                        result = await response.json() if response.text else {}
                        logger.info(f" commodities 数据推送成功")
                        return {
                            "category": category,
                            "status": "success",
                            "message": "推送成功",
                            "response": result
                        }
                    else:
                        error_text = await response.text()
                        logger.error(f" commodities 数据推送失败: {response.status}, {error_text}")
                        return {
                            "category": category,
                            "status": "failed",
                            "error": f"HTTP {response.status}: {error_text}"
                        }
        except Exception as e:
            logger.error(f" commodities 数据推送异常: {e}", exc_info=True)
            return {
                "category": category,
                "status": "failed",
                "error": str(e)
            }
    
    async def push_exchange_data(self, data: List[Dict]) -> Dict:
        """
        推送汇率数据（特殊格式，不需要AI总结）
        
        Args:
            data: 汇率数据列表，格式如 [{"日期":"2026-06-16","收盘":6.7565,"涨跌幅":-0.01}]
            
        Returns:
            推送结果
        """
        category = "exchange"
        if category not in self.category_endpoints:
            logger.error(f"未配置分类 '{category}' 的数据库接口")
            return {
                "category": category,
                "status": "failed",
                "error": f"未配置分类 '{category}' 的数据库接口"
            }
        
        endpoint_config = self.category_endpoints[category]
        
        # 检查必需配置
        if not endpoint_config.get("url") or not endpoint_config.get("api_key"):
            error_msg = f"❌ 错误：分类 '{category}' 未配置数据库接口！请在 .env 文件中设置 EXCHANGE_DB_ENDPOINT 和 EXCHANGE_DB_API_KEY"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        try:
            # 检查数据是否为空
            if not data:
                logger.warning("exchange 数据为空，跳过推送")
                return {
                    "category": category,
                    "status": "skipped",
                    "error": "数据为空，无需推送"
                }
            
            # 构建请求
            headers = {
                "Content-Type": "application/json",
                endpoint_config["header_name"]: endpoint_config["api_key"]
            }
            
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            
            # 将数据转换为JSON字符串
            data_json_str = json.dumps(data, ensure_ascii=False)
            
            logger.info(f"推送到数据库: {endpoint_config['url']}")
            logger.info(f"数据内容: {data_json_str}")
            
            async with aiohttp.ClientSession(timeout=timeout, trust_env=True) as session:
                async with session.post(
                    endpoint_config["url"],
                    headers=headers,
                    data=data_json_str.encode('utf-8')
                ) as response:
                    if response.status in [200, 201]:
                        result = await response.json() if response.text else {}
                        logger.info(f" exchange 数据推送成功")
                        return {
                            "category": category,
                            "status": "success",
                            "message": "推送成功",
                            "response": result
                        }
                    else:
                        error_text = await response.text()
                        logger.error(f" exchange 数据推送失败: {response.status}, {error_text}")
                        return {
                            "category": category,
                            "status": "failed",
                            "error": f"HTTP {response.status}: {error_text}"
                        }
        except Exception as e:
            logger.error(f" exchange 数据推送异常: {e}", exc_info=True)
            return {
                "category": category,
                "status": "failed",
                "error": str(e)
            }
    
    async def push_retail_data(self, data: List[Dict]) -> Dict:
        """
        推送 CPCA 乘用车零售数据（特殊格式，不需要AI总结）
        
        Args:
            data: 零售数据列表，格式如 [{"链接":"...","正文":"..."}]
            
        Returns:
            推送结果
        """
        category = "retail"
        if category not in self.category_endpoints:
            logger.error(f"未配置分类 '{category}' 的数据库接口")
            return {
                "category": category,
                "status": "failed",
                "error": f"未配置分类 '{category}' 的数据库接口"
            }
        
        endpoint_config = self.category_endpoints[category]
        
        # 检查必需配置
        if not endpoint_config.get("url") or not endpoint_config.get("api_key"):
            error_msg = f"❌ 错误：分类 '{category}' 未配置数据库接口！请在 .env 文件中设置 RETAIL_DB_ENDPOINT 和 RETAIL_DB_API_KEY"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        try:
            # 检查数据是否为空
            if not data:
                logger.warning("retail 数据为空，跳过推送")
                return {
                    "category": category,
                    "status": "skipped",
                    "error": "数据为空，无需推送"
                }
            
            # 构建请求
            headers = {
                "Content-Type": "application/json",
                endpoint_config["header_name"]: endpoint_config["api_key"]
            }
            
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            
            # 将数据转换为JSON字符串
            data_json_str = json.dumps(data, ensure_ascii=False)
            
            logger.info(f"推送到数据库: {endpoint_config['url']}")
            logger.info(f"数据内容: {data_json_str}")
            logger.debug(f"JSON序列化后的内容(前500字符): {data_json_str[:500]}")
            
            async with aiohttp.ClientSession(timeout=timeout, trust_env=True) as session:
                async with session.post(
                    endpoint_config["url"],
                    headers=headers,
                    data=data_json_str.encode('utf-8')
                ) as response:
                    if response.status in [200, 201]:
                        result = await response.json() if response.text else {}
                        logger.info(f"✅ retail 数据推送成功")
                        return {
                            "category": category,
                            "status": "success",
                            "message": "推送成功",
                            "response": result
                        }
                    else:
                        error_text = await response.text()
                        logger.error(f"❌ retail 数据推送失败: {response.status}, {error_text}")
                        return {
                            "category": category,
                            "status": "failed",
                            "error": f"HTTP {response.status}: {error_text}"
                        }
        except Exception as e:
            logger.error(f"❌ retail 数据推送异常: {e}", exc_info=True)
            return {
                "category": category,
                "status": "failed",
                "error": str(e)
            }
    
    async def push_domestic_policy_data(self, data: List[Dict]) -> Dict:
        """
        推送 CPCA 国内政策数据（特殊格式，不需要AI总结）
        数据库参数使用 policy 的配置
        
        Args:
            data: 政策数据列表，格式如 [{"日期":"...","分类":"...","标题":"...","摘要":"...","url":"..."}]
            
        Returns:
            推送结果
        """
        category = "domestic_policy"
        if category not in self.category_endpoints:
            logger.error(f"未配置分类 '{category}' 的数据库接口")
            return {
                "category": category,
                "status": "failed",
                "error": f"未配置分类 '{category}' 的数据库接口"
            }
        
        endpoint_config = self.category_endpoints[category]
        
        # 检查必需配置
        if not endpoint_config.get("url") or not endpoint_config.get("api_key"):
            error_msg = f"❌ 错误：分类 '{category}' 未配置数据库接口！请在 .env 文件中设置 POLICY_DB_ENDPOINT 和 POLICY_DB_API_KEY"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        try:
            # 检查数据是否为空
            if not data:
                logger.warning("domestic_policy 数据为空，跳过推送")
                return {
                    "category": category,
                    "status": "skipped",
                    "error": "数据为空，无需推送"
                }
            
            # 构建请求
            headers = {
                "Content-Type": "application/json",
                endpoint_config["header_name"]: endpoint_config["api_key"]
            }
            
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            
            # 将数据转换为JSON字符串
            data_json_str = json.dumps(data, ensure_ascii=False)
            
            logger.info(f"推送到数据库: {endpoint_config['url']}")
            logger.info(f"数据内容: {data_json_str}")
            logger.debug(f"JSON序列化后的内容(前500字符): {data_json_str[:500]}")
            
            async with aiohttp.ClientSession(timeout=timeout, trust_env=True) as session:
                async with session.post(
                    endpoint_config["url"],
                    headers=headers,
                    data=data_json_str.encode('utf-8')
                ) as response:
                    if response.status in [200, 201]:
                        result = await response.json() if response.text else {}
                        logger.info(f"✅ domestic_policy 数据推送成功")
                        return {
                            "category": category,
                            "status": "success",
                            "message": "推送成功",
                            "response": result
                        }
                    else:
                        error_text = await response.text()
                        logger.error(f"❌ domestic_policy 数据推送失败: {response.status}, {error_text}")
                        return {
                            "category": category,
                            "status": "failed",
                            "error": f"HTTP {response.status}: {error_text}"
                        }
        except Exception as e:
            logger.error(f"❌ domestic_policy 数据推送异常: {e}", exc_info=True)
            return {
                "category": category,
                "status": "failed",
                "error": str(e)
            }
    
    async def push_policy_summaries(self, summaries: List[Dict]) -> List[Dict]:
        """
        推送policy类总结
        
        Args:
            summaries: 总结数据列表（已经是JSON数组格式的字符串）
            
        Returns:
            推送结果列表
        """
        category = "policy"
        if category not in self.category_endpoints:
            logger.error(f"未配置分类 '{category}' 的数据库接口")
            return []
        
        endpoint_config = self.category_endpoints[category]
        
        # 检查必需配置
        if not endpoint_config.get("url") or not endpoint_config.get("api_key"):
            error_msg = f"❌ 错误：分类 '{category}' 未配置数据库接口！请在 .env 文件中设置 POLICY_DB_ENDPOINT 和 POLICY_DB_API_KEY"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        # 过滤出该分类的成功总结
        policy_summaries = [
            s for s in summaries 
            if s.get('status') == 'success' and category in s.get('file_path', '')
        ]
        
        if not policy_summaries:
            logger.info(f"没有需要推送的 {category} 总结")
            return []
        
        logger.info(f"开始推送 {len(policy_summaries)} 个 {category} 总结到数据库")
        
        # 并发推送所有该分类的总结
        tasks = []
        for summary in policy_summaries:
            task = self._push_single_to_policy(summary, endpoint_config)
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 处理结果
        push_results = []
        success_count = 0
        fail_count = 0
        
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"推送任务异常: {result}")
                push_results.append({
                    "file_path": policy_summaries[i].get("file_path", ""),
                    "category": category,
                    "status": "failed",
                    "error": str(result)
                })
                fail_count += 1
            else:
                push_results.append(result)
                if result['status'] == 'success':
                    success_count += 1
                else:
                    fail_count += 1
        
        logger.info(f"{category} 推送完成: 成功 {success_count} 个, 失败 {fail_count} 个")
        
        return push_results
    
    async def _push_single_to_policy(self, summary_data: Dict, endpoint_config: Dict) -> Dict:
        """
        推送单个policy总结
        
        Args:
            summary_data: 总结数据
            endpoint_config: 接口配置
            
        Returns:
            推送结果
        """
        try:
            # summary已经是JSON字符串格式
            summary_json_str = summary_data.get("summary", "")
            
            # 调试：打印 AI 返回的原始内容和类型
            logger.info(f"AI返回内容的类型: {type(summary_json_str)}")
            logger.info(f"AI返回内容的前100个字符: {repr(summary_json_str[:100])}")
            logger.info(f"AI返回内容长度: {len(summary_json_str)}")
            
            # 验证JSON格式
            try:
                cleaned_str = _strip_markdown_code_fence(summary_json_str)
                
                # 查找 JSON 数组或对象的起始位置
                json_start = -1
                for i, char in enumerate(cleaned_str):
                    if char == '[' or char == '{':
                        json_start = i
                        break
                
                if json_start > 0:
                    logger.warning(f"检测到 JSON 前有 {json_start} 个非 JSON 字符，截取处理")
                    cleaned_str = cleaned_str[json_start:]
                elif json_start == -1:
                    logger.error("未找到 JSON 起始标记 ([ 或 {)")
                    logger.error(f"完整内容: {repr(summary_json_str[:200])}")
                    return {
                        "file_path": summary_data.get("file_path", ""),
                        "category": "policy",
                        "status": "failed",
                        "error": "未找到 JSON 起始标记"
                    }
                
                # 尝试解析 JSON
                summary_json = None
                try:
                    summary_json = json.loads(cleaned_str)
                except json.JSONDecodeError as e:
                    logger.warning(f"Policy 标准 JSON 解析失败: {e}")
                    if HAS_JSON5:
                        try:
                            logger.info("尝试使用 json5 解析...")
                            summary_json = json5.loads(cleaned_str)
                            logger.info("✅ 使用 json5 成功解析非标准 JSON")
                        except Exception as json5_error:
                            logger.error(f"json5 也失败了: {json5_error}")
                            return {
                                "file_path": summary_data.get("file_path", ""),
                                "category": "policy",
                                "status": "failed",
                                "error": f"JSON解析失败（标准+json5）: {str(e)}"
                            }
                    else:
                        return {
                            "file_path": summary_data.get("file_path", ""),
                            "category": "policy",
                            "status": "failed",
                            "error": f"JSON解析失败: {str(e)}"
                        }
                
                if not isinstance(summary_json, list):
                    return {
                        "file_path": summary_data.get("file_path", ""),
                        "category": "policy",
                        "status": "failed",
                        "error": f"JSON格式错误，期望数组，实际类型: {type(summary_json).__name__}"
                    }
                
                if len(summary_json) == 0:
                    logger.warning(f"Policy总结数组为空，跳过推送")
                    return {
                        "file_path": summary_data.get("file_path", ""),
                        "category": "policy",
                        "status": "skipped",
                        "error": "数据为空，无需推送"
                    }
                
                # 🔧 字段名修正：将 AI 可能输出的英文字段名转换为中文
                field_mapping = {
                    "title": "标题",
                    "date": "日期",
                    "category": "分类",
                    "summary": "摘要",
                    "content": "摘要",
                    "url": "url",
                    "link": "url"
                }
                
                corrected_count = 0
                for item in summary_json:
                    if isinstance(item, dict):
                        keys_to_update = []
                        for key in item.keys():
                            if key in field_mapping and key != field_mapping[key]:
                                keys_to_update.append(key)
                        
                        for old_key in keys_to_update:
                            new_key = field_mapping[old_key]
                            if new_key not in item:
                                item[new_key] = item.pop(old_key)
                                corrected_count += 1
                                logger.warning(f"⚠️ 字段名修正: '{old_key}' -> '{new_key}'")
                
                if corrected_count > 0:
                    logger.info(f"✅ 共修正 {corrected_count} 个字段名")
                
                # 重新序列化为标准 JSON
                summary_json_str = json.dumps(summary_json, ensure_ascii=False)
                logger.info(f"✅ JSON 解析成功，包含 {len(summary_json)} 条记录")
            except json.JSONDecodeError as e:
                return {
                    "file_path": summary_data.get("file_path", ""),
                    "category": "policy",
                    "status": "failed",
                    "error": f"JSON解析失败: {str(e)}"
                }
            
            # 构建请求
            headers = {
                "Content-Type": "application/json",
                endpoint_config["header_name"]: endpoint_config["api_key"]
            }
            
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            
            file_path = summary_data.get("file_path", "")
            logger.info(f"推送到数据库: {file_path}")
            
            async with aiohttp.ClientSession(timeout=timeout, trust_env=True) as session:
                async with session.post(
                    endpoint_config["url"], 
                    headers=headers, 
                    data=summary_json_str.encode('utf-8')
                ) as response:
                    if response.status in [200, 201]:
                        result = await response.json() if response.text else {}
                        logger.info(f"✅ 推送成功: {file_path}")
                        return {
                            "file_path": file_path,
                            "category": "policy",
                            "status": "success",
                            "response": result
                        }
                    else:
                        error_text = await response.text()
                        logger.error(f"推送失败: {response.status}, {error_text}")
                        return {
                            "file_path": file_path,
                            "category": "policy",
                            "status": "failed",
                            "error": f"HTTP {response.status}: {error_text}"
                        }
                        
        except Exception as e:
            logger.error(f"推送异常: {summary_data.get('file_path')}, 错误: {e}", exc_info=True)
            return {
                "file_path": summary_data.get("file_path", ""),
                "category": "policy",
                "status": "failed",
                "error": str(e)
            }
    
    async def push_by_category(self, summaries: List[Dict]) -> Dict[str, List[Dict]]:
        """
        按分类分别推送总结
        
        Args:
            summaries: 总结数据列表
            
        Returns:
            按分类分组的推送结果 {"分类名": [结果列表], ...}
        """
        if not summaries:
            logger.warning("没有需要推送的总结")
            return {}
        
        logger.info(f"开始按分类推送，共 {len(summaries)} 个总结")
        
        # 按分类分组
        categorized_results = {}
        
        # 推送tier1类
        tier1_results = await self.push_tier1_summaries(summaries)
        if tier1_results:
            categorized_results["tier1"] = tier1_results
        
        # 推送competitor类
        competitor_results = await self.push_competitor_summaries(summaries)
        if competitor_results:
            categorized_results["competitor"] = competitor_results
        
        # 推送technique类
        technique_results = await self.push_technique_summaries(summaries)
        if technique_results:
            categorized_results["technique"] = technique_results
        
        # 推送policy类
        policy_results = await self.push_policy_summaries(summaries)
        if policy_results:
            categorized_results["policy"] = policy_results
        
        # TODO: 在这里添加其他分类的推送逻辑
        # market_results = await self.push_market_summaries(summaries)
        # if market_results:
        #     categorized_results["市场类"] = market_results
        
        # tech_results = await self.push_tech_summaries(summaries)
        # if tech_results:
        #     categorized_results["技术类"] = tech_results
        
        # company_results = await self.push_company_summaries(summaries)
        # if company_results:
        #     categorized_results["企业类"] = company_results
        
        # 统计总结果
        total_success = sum(
            1 for results in categorized_results.values()
            for r in results if r.get('status') == 'success'
        )
        total_fail = sum(
            1 for results in categorized_results.values()
            for r in results if r.get('status') == 'failed'
        )
        
        logger.info(f"所有分类推送完成: 成功 {total_success} 个, 失败 {total_fail} 个")
        
        return categorized_results
    
    async def push_all_summaries(self, summaries: List[Dict]) -> List[Dict]:
        """
        兼容旧接口：推送所有总结（按分类分别处理）
        
        Args:
            summaries: 总结数据列表
            
        Returns:
            推送结果列表（扁平化）
        """
        categorized_results = await self.push_by_category(summaries)
        
        # 扁平化结果
        all_results = []
        for category_results in categorized_results.values():
            all_results.extend(category_results)
        
        return all_results
