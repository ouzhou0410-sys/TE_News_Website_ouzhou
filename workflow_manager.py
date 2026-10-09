"""
工作流管理器 - 整合文件监控、AI总结、数据库推送和文件清理
"""
import asyncio
import json
import os
from typing import List, Dict
from workflow_utils.logger import logger
from config.settings import config
from monitor.file_monitor import FileMonitor
from processor.summary_processor import SummaryProcessor
from processor.db_pusher import DatabasePusher
from workflow_utils.file_utils import match_prompts_to_files, cleanup_files


class WorkflowManager:
    """工作流管理器"""
    
    def __init__(self):
        self.summary_processor = SummaryProcessor()
        self.db_pusher = DatabasePusher()  # 启用数据库推送
        self.file_monitor = None
        
    def _print_summaries(self, summaries: List[Dict]):
        """
        打印总结结果到控制台和日志
        
        Args:
            summaries: 总结数据列表
        """
        logger.info("\n" + "=" * 80)
        logger.info("📄 AI 总结结果")
        logger.info("=" * 80)
        
        for i, summary_data in enumerate(summaries, 1):
            file_path = summary_data.get('file_path', 'Unknown')
            summary = summary_data.get('summary', 'No summary')
            
            # 从文件路径提取分类
            import os
            filename = os.path.basename(file_path)
            category = filename.split('_')[0] if '_' in filename else 'Unknown'
            
            logger.info(f"\n{'─' * 80}")
            logger.info(f"📌 [{i}] 分类: {category}")
            logger.info(f"📁 文件: {file_path}")
            logger.info(f"{'─' * 80}")
            logger.info(f"\n{summary}\n")
        
        logger.info("=" * 80)
        logger.info(f"✅ 共输出 {len(summaries)} 个总结")
        logger.info("=" * 80 + "\n")
        
        # 同时保存到文件（方便后续查看）
        self._save_summaries_to_file(summaries)
    
    def _save_summaries_to_file(self, summaries: List[Dict]):
        """
        保存总结结果到文件
        
        Args:
            summaries: 总结数据列表
        """
        import json
        from datetime import datetime
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_file = f"summaries_{timestamp}.json"
        
        try:
            # 构建更友好的输出格式
            output_data = {
                "生成时间": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                "总结数量": len(summaries),
                "总结详情": []
            }
            
            for summary_data in summaries:
                file_path = summary_data.get('file_path', 'Unknown')
                summary = summary_data.get('summary', 'No summary')
                status = summary_data.get('status', 'unknown')
                
                # 从文件路径提取分类
                import os
                filename = os.path.basename(file_path)
                category = filename.split('_')[0] if '_' in filename else 'Unknown'
                
                detail = {
                    "分类": category,
                    "源文件": file_path,
                    "状态": status,
                    "AI总结内容": summary
                }
                
                # 如果有错误信息，也记录下来
                if summary_data.get('error'):
                    detail["错误信息"] = summary_data['error']
                
                output_data["总结详情"].append(detail)
            
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(output_data, f, ensure_ascii=False, indent=2)
            logger.info(f"💾 总结结果已保存到: {output_file}")
        except Exception as e:
            logger.error(f"保存总结结果失败: {e}")
    
    def _save_summaries_by_category(self, summaries: List[Dict]):
        """
        按分类分别保存总结文件
        
        Args:
            summaries: 总结数据列表
        """
        import json
        from datetime import datetime
        import os
        
        # 按分类分组
        categorized = {}
        for summary_data in summaries:
            file_path = summary_data.get('file_path', 'Unknown')
            filename = os.path.basename(file_path)
            category = filename.split('_')[0] if '_' in filename else 'Unknown'
            
            if category not in categorized:
                categorized[category] = []
            categorized[category].append(summary_data)
        
        # 为每个分类生成独立的总结文件
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        for category, category_summaries in categorized.items():
            output_file = f"summaries_{category}_{timestamp}.json"
            
            try:
                # 构建输出数据
                output_data = {
                    "分类": category,
                    "生成时间": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    "总结数量": len(category_summaries),
                    "总结详情": []
                }
                
                for summary_data in category_summaries:
                    detail = {
                        "源文件": summary_data.get('file_path', 'Unknown'),
                        "状态": summary_data.get('status', 'unknown'),
                        "AI总结内容": summary_data.get('summary', 'No summary')
                    }
                    
                    if summary_data.get('error'):
                        detail["错误信息"] = summary_data['error']
                    
                    output_data["总结详情"].append(detail)
                
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(output_data, f, ensure_ascii=False, indent=2)
                
                logger.info(f"💾 [{category}] 分类总结已保存到: {output_file}")
            except Exception as e:
                logger.error(f"保存[{category}]分类总结失败: {e}")
    
    async def _process_direct_data_files(self, data_files: List[str], data_type: str):
        """
        处理直接数据文件（跳过AI总结，直接推送数据库）
        
        Args:
            data_files: 文件路径列表
            data_type: 数据类型（commodities 或 exchange）
        """
        logger.info(f"📦 开始处理 {data_type} 数据...")
        
        # 记录成功处理的文件，用于后续清理
        successful_files = []
        
        for file_path in data_files:
            try:
                # 读取 JSON 文件
                with open(file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                # 检查数据是否为空
                if not data:
                    logger.warning(f"文件 {file_path} 数据为空，跳过推送")
                    continue
                
                logger.info(f"读取到 {len(data)} 条{data_type}数据: {data}")
                
                # 根据数据类型推送到不同的数据库
                if data_type == 'commodities':
                    logger.info(f" 推送 {data_type} 数据到数据库...")
                    push_result = await self.db_pusher.push_commodities_data(data)
                elif data_type == 'exchange':
                    logger.info(f"📤 推送 {data_type} 数据到数据库...")
                    push_result = await self.db_pusher.push_exchange_data(data)
                elif data_type == 'retail':
                    logger.info(f"📤 推送 {data_type} 数据到数据库...")
                    push_result = await self.db_pusher.push_retail_data(data)
                elif data_type == 'domestic_policy':
                    logger.info(f"📤 推送 {data_type} 数据到数据库...")
                    push_result = await self.db_pusher.push_domestic_policy_data(data)
                else:
                    logger.error(f"不支持的数据类型: {data_type}")
                    continue
                
                if push_result.get('status') == 'success':
                    logger.info(f" {data_type} 数据推送成功: {push_result.get('message', '')}")
                    successful_files.append(file_path)  # 记录成功处理的文件
                else:
                    logger.error(f" {data_type} 数据推送失败: {push_result.get('error', 'Unknown error')}")
                
            except Exception as e:
                logger.error(f"处理 {data_type} 文件失败 {file_path}: {e}", exc_info=True)
        
        # 清理成功处理的文件
        if successful_files:
            logger.info(f"🗑️ 清理已成功推送的 {data_type} 文件...")
            cleanup_files(successful_files)
            logger.info(f"✅ 已清理 {len(successful_files)} 个 {data_type} 文件")
        
        logger.info(f"✅ {data_type} 文件处理完成")

    async def process_new_files(self, new_files: List[str]):
        """
        处理新文件的核心流程
            
        Args:
            new_files: 新检测到的文件路径列表
        """
        logger.info("=" * 60)
        logger.info(f"开始处理 {len(new_files)} 个新文件")
        logger.info("=" * 60)
            
        try:
            # 步骤0: 分离直接数据文件和其他文件
            direct_data_files = {'commodities': [], 'exchange': [], 'retail': [], 'domestic_policy': []}
            other_files = []
                
            for file_path in new_files:
                filename = os.path.basename(file_path)
                if filename.startswith('commodities_'):
                    direct_data_files['commodities'].append(file_path)
                    logger.info(f"检测到 commodities 文件（跳过AI总结）: {filename}")
                elif filename.startswith('exchange_'):
                    direct_data_files['exchange'].append(file_path)
                    logger.info(f"检测到 exchange 文件（跳过AI总结）: {filename}")
                elif filename.startswith('retail_'):
                    direct_data_files['retail'].append(file_path)
                    logger.info(f"检测到 retail 文件（跳过AI总结）: {filename}")
                elif filename.startswith('domestic_policy_'):
                    direct_data_files['domestic_policy'].append(file_path)
                    logger.info(f"检测到 domestic_policy 文件（跳过AI总结）: {filename}")
                else:
                    other_files.append(file_path)
                
            # 步骤0.5: 处理直接数据文件（直接推送数据库）
            if any(direct_data_files.values()):
                logger.info("\n" + "=" * 60)
                logger.info(f"处理直接数据文件")
                logger.info("=" * 60)
                
                # 处理 commodities 文件
                if direct_data_files['commodities']:
                    await self._process_direct_data_files(
                        direct_data_files['commodities'], 
                        'commodities'
                    )
                
                # 处理 exchange 文件
                if direct_data_files['exchange']:
                    await self._process_direct_data_files(
                        direct_data_files['exchange'], 
                        'exchange'
                    )
                
                # 处理 retail 文件
                if direct_data_files['retail']:
                    await self._process_direct_data_files(
                        direct_data_files['retail'], 
                        'retail'
                    )
                
                # 处理 domestic_policy 文件
                if direct_data_files['domestic_policy']:
                    await self._process_direct_data_files(
                        direct_data_files['domestic_policy'], 
                        'domestic_policy'
                    )
                
            # 步飤1: 为其他文件匹配提示词
            if other_files:
                logger.info("\n📝 步飤1: 匹配提示词...")
                file_prompt_pairs = match_prompts_to_files(other_files)
                                
                if not file_prompt_pairs:
                    logger.warning("没有成功匹配提示词的文件，跳过 AI 总结流程")
                    # commodities 和 exchange 已经在前面的步骤0.5处理完成，可以直接返回
                    logger.info("✅ 直接数据文件已处理完成")
                else:
                    # 步顴2: AI并行总结
                    logger.info("🤖 步骤2: AI总结处理...")
                    summaries = await self.summary_processor.process_all_files(file_prompt_pairs)
                        
                    # 检查总结结果
                    successful_summaries = [s for s in summaries if s.get('status') == 'success']
                    failed_summaries = [s for s in summaries if s.get('status') == 'failed']
                        
                    logger.info(f"总结完成: 成功 {len(successful_summaries)} 个, 失败 {len(failed_summaries)} 个")
                        
                    if not successful_summaries:
                        logger.error("所有文件总结失败，中止后续流程")
                        return
                        
                    # 【重要】先生成总结文件，再推送数据库（确保即使推送失败也有总结）
                    logger.info("💾 步骤2.5: 生成AI总结文件...")
                    self._print_summaries(summaries)  # 这会触发 _save_summaries_to_file 和 _save_summaries_by_category
                        
                    # 步顴3: 按分类推送到数据库
                    logger.info("📤 步骤3: 按分类推送到数据库...")
                    try:
                        push_results = await self.db_pusher.push_by_category(successful_summaries)
                            
                        # 检查推送结果
                        total_success = sum(
                            1 for results in push_results.values()
                            for r in results if r.get('status') == 'success'
                        )
                        total_fail = sum(
                            1 for results in push_results.values()
                            for r in results if r.get('status') == 'failed'
                        )
                            
                        logger.info(f"数据库推送完成: 成功 {total_success} 个, 失败 {total_fail} 个")
                            
                        # 打印推送结果详情
                        for category, results in push_results.items():
                            cat_success = sum(1 for r in results if r.get('status') == 'success')
                            cat_fail = sum(1 for r in results if r.get('status') == 'failed')
                            logger.info(f"  [{category}] 成功: {cat_success}, 失败: {cat_fail}")
                                
                            # 打印失败的详情
                            failed_results = [r for r in results if r.get('status') == 'failed']
                            if failed_results:
                                logger.warning(f"  [{category}] 失败详情:")
                                for fr in failed_results[:3]:  # 最多显示3个
                                    logger.warning(f"    - {fr.get('file_path', 'Unknown')}: {fr.get('error', 'Unknown error')}")
                    except Exception as e:
                        logger.error(f" 数据库推送失败: {e}", exc_info=True)
                        logger.warning("⚠️  虽然数据库推送失败，但AI总结文件已生成，请检查 summaries_*.json 文件")
                        
                    # 步飤4: 清理已处理完成的output文件
                    logger.info("🗑️ 步飤4: 清理已处理的output文件...")
                    cleanup_files([s['file_path'] for s in successful_summaries])
                    logger.info("✅ 已清理成功处理的原始文件")
                
            logger.info("=" * 60)
            logger.info("✅ 工作流执行完成")
            logger.info("=" * 60)
                
        except Exception as e:
            logger.error(f"工作流执行失败: {e}", exc_info=True)
            logger.warning("发生异常，保留所有文件以便排查问题")
            # 即使出现异常，也尝试保存已生成的总结
            if 'summaries' in locals() and summaries:
                try:
                    logger.info("💾 尝试保存已生成的AI总结...")
                    self._save_summaries_to_file(summaries)
                    self._save_summaries_by_category(summaries)
                except Exception as save_error:
                    logger.error(f"保存总结文件也失败: {save_error}")
    
    def start(self):
        """启动工作流"""
        logger.info("🚀 启动自动化工作流...")
        
        # 验证配置
        try:
            config.validate()
        except ValueError as e:
            logger.error(f"配置验证失败: {e}")
            return
        
        # 创建文件监控器
        self.file_monitor = FileMonitor(callback=self.process_new_files)
        
        try:
            # 启动文件监控
            self.file_monitor.start()
            
            # 将主线程的事件循环传递给监控器（线程安全）
            loop = asyncio.get_event_loop()
            self.file_monitor.handler.set_event_loop(loop)
            
            logger.info("👂 正在监听output文件夹，按 Ctrl+C 停止...")
            
            # 保持运行
            while True:
                loop.run_until_complete(asyncio.sleep(1))
                
        except KeyboardInterrupt:
            logger.info("\n⏹️ 收到停止信号")
        finally:
            # 停止监控
            if self.file_monitor:
                self.file_monitor.stop()
            logger.info("👋 工作流已停止")


def main():
    """主函数"""
    manager = WorkflowManager()
    manager.start()


if __name__ == "__main__":
    main()
