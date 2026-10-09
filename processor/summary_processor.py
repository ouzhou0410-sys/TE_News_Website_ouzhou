"""
AI总结处理模块 - 使用DeepSeek API进行异步并行总结
"""
import asyncio
import aiohttp
import json
from typing import List, Dict, Optional, Tuple
from workflow_utils.logger import logger
from config.settings import config


class SummaryProcessor:
    """AI总结处理器"""
    
    def __init__(self):
        self.api_key = config.LLM_API_KEY
        self.api_url = config.LLM_API_URL
        self.model = config.LLM_MODEL
        self.timeout = config.REQUEST_TIMEOUT
        self.max_concurrent = config.MAX_CONCURRENT_REQUESTS
        self.semaphore = asyncio.Semaphore(self.max_concurrent)  # 控制并发数
        
    async def summarize_single_file(
        self, 
        file_path: str, 
        prompt: str,
        retry_times: int = config.RETRY_TIMES
    ) -> Dict:
        """
        异步处理单个文件的总结（带重试机制）
        
        Args:
            file_path: 文件路径
            prompt: 提示词
            retry_times: 重试次数
            
        Returns:
            包含总结结果的字典
        """
        # 从文件路径提取分类名称
        import os
        filename = os.path.basename(file_path)
        category = None
        if filename.startswith('tier1_'):
            category = 'tier1'
        elif filename.startswith('policy_'):
            category = 'policy'
        elif filename.startswith('competitor_'):
            category = 'competitor'
        elif filename.startswith('technique_'):
            category = 'technique'
        else:
            # 默认不开启思考模式
            category = 'unknown'
        
        for attempt in range(1, retry_times + 1):
            try:
                async with self.semaphore:  # 限制并发数
                    logger.info(f"开始处理文件 [{attempt}/{retry_times}]: {file_path} (分类: {category})")
                    
                    # 读取文件内容
                    content = await self._read_file_async(file_path)
                    if not content:
                        return {
                            "file_path": file_path,
                            "status": "failed",
                            "error": "文件读取失败"
                        }
                    
                    # 调用DeepSeek API（传入分类信息）
                    summary = await self._call_deepseek_api(content, prompt, category)
                    
                    if summary:
                        logger.info(f"✅ 文件总结成功: {file_path}")
                        return {
                            "file_path": file_path,
                            "summary": summary,
                            "status": "success"
                        }
                    else:
                        logger.warning(f"API返回空结果，尝试重试: {file_path}")
                        
            except asyncio.TimeoutError:
                logger.error(f"请求超时 [{attempt}/{retry_times}]: {file_path}")
                if attempt == retry_times:
                    return {
                        "file_path": file_path,
                        "status": "failed",
                        "error": "请求超时"
                    }
                    
            except Exception as e:
                logger.error(f"处理失败 [{attempt}/{retry_times}] {file_path}: {e}")
                if attempt == retry_times:
                    return {
                        "file_path": file_path,
                        "status": "failed",
                        "error": str(e)
                    }
                
                # 等待后重试
                wait_time = 2 ** attempt  # 指数退避
                logger.info(f"等待 {wait_time} 秒后重试...")
                await asyncio.sleep(wait_time)
        
        return {
            "file_path": file_path,
            "status": "failed",
            "error": "所有重试均失败"
        }
    
    async def _read_file_async(self, file_path: str) -> Optional[str]:
        """异步读取文件内容"""
        try:
            loop = asyncio.get_event_loop()
            def read_sync():
                with open(file_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            
            content = await loop.run_in_executor(None, read_sync)
            return json.dumps(content, ensure_ascii=False)
        except Exception as e:
            logger.error(f"读取文件失败: {file_path}, 错误: {e}")
            return None
    
    async def _call_deepseek_api(
        self, 
        content: str, 
        prompt: str,
        category: str = 'unknown'
    ) -> Optional[str]:
        """
        调用DeepSeek API
        
        Args:
            content: 新闻内容（JSON字符串）
            prompt: 提示词
            category: 分类名称（用于决定是否开启思考模式）
            
        Returns:
            总结文本，失败返回None
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        # 根据分类决定是否开启思考模式
        # 【配置位置】在这里添加新的分类配置
        enable_thinking_categories = ['competitor', 'technique', 'policy']  # 需要开启思考模式的分类
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": f"请总结以下新闻内容：\n\n{content}"}
            ],
            "temperature": 0.3,
            "max_tokens": 350000,
            "stream": True,
        }
        
        # 如果分类需要开启思考模式，添加相关参数
        if category in enable_thinking_categories:
            payload["reasoning_effort"] = "high"  # 思考强度：high 或 max
            payload["extra_body"] = {
                "thinking": {
                    "type": "enabled"  # 开启思考模式
                }
            }
            logger.info(f"✅ 分类 '{category}' 已开启思考模式")
        else:
            logger.info(f"⚪ 分类 '{category}' 未开启思考模式")

        timeout = aiohttp.ClientTimeout(
            total=600,  # 总超时设为10分钟，防止长推理被切断
            sock_read=240  # 只要模型在吐字（每60秒内有数据），就不算超时
        )

        full_content = []
        
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(self.api_url, headers=headers, json=payload) as response:
                if response.status == 200:
                    full_content = []
                    try:
                        # 1. 遍历异步数据流 (SSE格式)
                        async for line in response.content:
                            decoded_line = line.decode('utf-8').strip()

                            # 2. 过滤空行和结束标记
                            if not decoded_line or decoded_line.startswith(':'):
                                continue
                            if decoded_line == 'data: [DONE]':
                                break

                            # 3. 解析每一行的 JSON 数据
                            if decoded_line.startswith('data: '):
                                json_str = decoded_line[6:]  # 去掉 "data: " 前缀
                                try:
                                    chunk_data = json.loads(json_str)
                                    # 提取增量内容 (delta)
                                    delta = chunk_data.get('choices', [{}])[0].get('delta', {}).get('content', '')
                                    if delta:
                                        full_content.append(delta)
                                except json.JSONDecodeError:
                                    # 偶尔会有非标准格式的片段，跳过即可
                                    pass

                    except Exception as e:
                        logger.error(f"流式读取异常: {e}")
                        return None

                    summary = "".join(full_content).strip()
                    logger.info(f"AI返回内容长度: {len(summary)}")
                    return summary if summary else None

                else:
                    error_text = await response.text()
                    logger.error(f"API请求失败: {response.status}, {error_text}")
                    return None
    
    async def process_all_files(
        self, 
        file_prompt_pairs: List[Tuple[str, str]]
    ) -> List[Dict]:
        """
        并行处理所有文件
        
        Args:
            file_prompt_pairs: [(文件路径, 提示词)] 列表
            
        Returns:
            处理结果列表
        """
        if not file_prompt_pairs:
            logger.warning("没有需要处理的文件")
            return []
        
        logger.info(f"开始并行处理 {len(file_prompt_pairs)} 个文件")
        
        # 创建所有任务
        tasks = []
        for file_path, prompt in file_prompt_pairs:
            task = self.summarize_single_file(file_path, prompt)
            tasks.append(task)
        
        # 并发执行所有任务
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 处理结果
        processed_results = []
        success_count = 0
        fail_count = 0
        
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"任务异常: {result}")
                processed_results.append({
                    "file_path": file_prompt_pairs[i][0],
                    "status": "failed",
                    "error": str(result)
                })
                fail_count += 1
            else:
                processed_results.append(result)
                if result['status'] == 'success':
                    success_count += 1
                else:
                    fail_count += 1
        
        logger.info(f"处理完成: 成功 {success_count} 个, 失败 {fail_count} 个")
        
        return processed_results
