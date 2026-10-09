"""
文件监控模块 - 使用watchdog监听output文件夹
"""
import time
import asyncio
from typing import Callable, List
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileCreatedEvent
from workflow_utils.logger import logger
from config.settings import config


class OutputFileHandler(FileSystemEventHandler):
    """output文件夹事件处理器
    
    注意：只监听文件创建事件（on_created）
    不监听修改（on_modified）和删除（on_deleted）事件
    """
    
    def __init__(self, callback: Callable):
        """
        初始化文件处理器
        
        Args:
            callback: 当检测到新文件时调用的回调函数（异步）
        """
        super().__init__()
        self.callback = callback
        self.new_files = []
        self.debounce_timer = None
        self.debounce_delay = 2  # 防抖延迟（秒）
        self.loop = None  # 主线程的事件循环
        
    def set_event_loop(self, loop):
        """设置主线程的事件循环（由主线程调用）"""
        self.loop = loop
        
    def on_created(self, event):
        """文件创建事件"""
        if not event.is_directory and event.src_path.endswith('.json'):
            logger.info(f"检测到新文件: {event.src_path}")
            
            # 添加到新文件列表
            if event.src_path not in self.new_files:
                self.new_files.append(event.src_path)
            
            # 防抖处理：等待一段时间后再触发处理
            if self.debounce_timer:
                self.debounce_timer.cancel()
            
            # 使用线程安全的方式调度异步任务到主线程
            if self.loop and self.loop.is_running():
                self.debounce_timer = self.loop.call_later(
                    self.debounce_delay,
                    lambda: asyncio.run_coroutine_threadsafe(
                        self._trigger_callback(), 
                        self.loop
                    )
                )
            else:
                logger.warning("事件循环未就绪，跳过本次文件处理")
    
    async def _trigger_callback(self):
        """触发回调函数处理新文件"""
        if self.new_files:
            files_to_process = self.new_files.copy()
            self.new_files.clear()
            
            logger.info(f"触发文件处理，共 {len(files_to_process)} 个文件")
            
            try:
                await self.callback(files_to_process)
            except Exception as e:
                logger.error(f"处理文件时出错: {e}", exc_info=True)


class FileMonitor:
    """文件监控器"""
    
    def __init__(self, callback: Callable):
        """
        初始化文件监控器
        
        Args:
            callback: 检测到新文件时的回调函数
        """
        self.observer = Observer()
        self.handler = OutputFileHandler(callback)
        self.watch_path = config.OUTPUT_FOLDER
        
    def start(self):
        """启动文件监控"""
        try:
            self.observer.schedule(self.handler, self.watch_path, recursive=False)
            self.observer.start()
            logger.info(f"✅ 文件监控已启动，监听目录: {self.watch_path}")
        except Exception as e:
            logger.error(f"启动文件监控失败: {e}", exc_info=True)
            raise
    
    def stop(self):
        """停止文件监控"""
        self.observer.stop()
        self.observer.join()
        logger.info("⏹️ 文件监控已停止")
    
    def is_running(self):
        """检查监控是否运行中"""
        return self.observer.is_alive()
