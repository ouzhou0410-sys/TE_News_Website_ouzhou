"""
CPCA 乘用车零售数据适配器
每周四抓取上周三发布的车市扫描报告中的乘用车段落
特点：不参与AI总结，直接推送数据库（类似 exchange/commodities）
"""
import requests
import re
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from workflow_utils.logger import logger
from utils import DEFAULT_HEADERS


class RetailAdapter:
    """CPCA 零售数据适配器（独立实现，不继承 BaseSiteAdapter）"""
    
    def __init__(self, keywords: List[str] = None, max_articles: int = 100, 
                 min_date: str = None):
        # 零售数据不需要关键词筛选
        self.keywords = keywords or []
        self.max_articles = max_articles
        self.min_date = min_date
        self.site_name = "retail"
        self.timeout = 30
        
        # CPCA 车市扫描 URL（固定）
        self.base_url = "https://www.cpcaauto.com"
        self.report_url = f"{self.base_url}/news.php?types=csjd&anid=128&nid=21"
        
        # 创建 session 并设置请求头
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        
    def _get_expected_date(self) -> str:
        """
        获取期望的日期（基于 min_date 参数）
        
        Returns:
            期望的日期字符串 (YYYY-MM-DD)，如果 min_date 未设置则返回 None
        """
        if self.min_date:
            return self.min_date
        return None
    
    def crawl(self) -> List[Dict]:
        """
        抓取零售数据（基于 min_date 验证日期）
        
        Returns:
            零售数据列表 [{"链接": "...", "正文": "..."}]
        """
        logger.info(f"开始抓取 CPCA 零售数据")
        print(f"[RetailAdapter] 开始抓取, min_date={self.min_date}")
        
        # 【关键】检查 min_date 是否设置
        expected_date = self._get_expected_date()
        if not expected_date:
            logger.warning("⚠️ min_date 未设置，无法验证日期，跳过抓取")
            print("[RetailAdapter] ⚠️ min_date 未设置，跳过")
            return []
        
        logger.info(f"期望的日期: {expected_date}")
        print(f"[RetailAdapter] 期望日期: {expected_date}")
        
        try:
            # 访问车市扫描页面
            logger.info(f"请求 URL: {self.report_url}")
            resp = self.session.get(self.report_url, timeout=self.timeout)
            resp.encoding = 'utf-8'
            
            logger.info(f"响应状态码: {resp.status_code}")
            print(f"[RetailAdapter] 响应状态码: {resp.status_code}")
            
            if resp.status_code != 200:
                logger.error(f"请求失败: {resp.status_code}")
                print(f"[RetailAdapter] 请求失败: {resp.status_code}")
                logger.debug(f"响应内容预览: {resp.text[:500]}")
                return []
            
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            # 【步骤1】从列表页找到匹配日期的文章链接
            list_div = soup.find('div', class_='list_d')
            if not list_div:
                logger.warning("未找到 <div class='list_d'> 列表区域")
                print("[RetailAdapter] ⚠️ 未找到 <div class='list_d'> 列表区域")
                return []
            
            # 查找所有 <li class="q">
            items = list_div.find_all('li', class_='q')
            logger.info(f"在列表中找到 {len(items)} 个条目")
            print(f"[RetailAdapter] 在列表中找到 {len(items)} 个条目")
            
            target_link = None
            found_dates = []
            for item in items:
                # 提取日期
                span = item.find('span')
                if not span:
                    continue
                
                span_text = span.get_text()
                # 兼容 YYYY-MM-DD 和 YYYY-M-D（单位数月/日）两种格式
                date_match = re.search(r'(\d{4})-(\d{1,2})-(\d{1,2})', span_text)
                if not date_match:
                    logger.info(f"条目 span 文本（无日期匹配）: '{span_text.strip()}'")
                    continue
                
                # 标准化为 YYYY-MM-DD 格式（补零）
                article_date = f"{date_match.group(1)}-{int(date_match.group(2)):02d}-{int(date_match.group(3)):02d}"
                found_dates.append(article_date)
                
                # 检查是否匹配期望日期
                if article_date == expected_date:
                    # 找到匹配的链接
                    link_tag = item.find('a', href=True)
                    if link_tag:
                        href = link_tag.get('href', '')
                        logger.debug(f"原始 href: {href}")
                        # 处理相对链接
                        if href.startswith('/'):
                            # 绝对路径：/newslist.php -> https://www.cpcaauto.com/newslist.php
                            href = f"{self.base_url}{href}"
                        elif not href.startswith('http'):
                            # 相对路径：newslist.php -> https://www.cpcaauto.com/newslist.php
                            href = f"{self.base_url}/{href}"
                        target_link = href
                        logger.info(f"✓ 找到匹配日期的文章: {article_date}, 链接: {href}")
                        break
            
            if not target_link:
                logger.warning(f"⚠️ 未找到日期为 {expected_date} 的文章")
                logger.warning(f"页面上实际找到的日期列表: {found_dates}")
                print(f"[RetailAdapter] ⚠️ 未找到日期为 {expected_date} 的文章")
                print(f"[RetailAdapter] 页面上实际找到的日期: {found_dates}")
                return []
            
            # 【步骤2】访问文章详情页
            logger.info(f"访问文章详情页: {target_link}")
            detail_resp = self.session.get(target_link, timeout=self.timeout)
            detail_resp.encoding = 'utf-8'
            
            if detail_resp.status_code != 200:
                logger.error(f"详情页请求失败: {detail_resp.status_code}")
                return []
            
            detail_soup = BeautifulSoup(detail_resp.text, 'html.parser')
            
            # 【步骤3】在详情页中提取第一句"初步统计"或"乘用车"段落（零售+批发数据）
            text_div = detail_soup.find('div', class_='text')
            pv_paragraph = None
            
            if text_div:
                # 提取所有段落文本，找到第一个以"初步统计"或"乘用车"开头的
                all_paragraphs = text_div.find_all(['p', 'span'])
                for p in all_paragraphs:
                    text = p.get_text(strip=True)
                    text = text.replace('&ensp;', ' ').replace('&nbsp;', ' ')
                    text = re.sub(r'\s+', ' ', text).strip()
                    
                    if text.startswith('初步统计') or text.startswith('乘用车'):
                        pv_paragraph = text
                        prefix_type = '初步统计' if text.startswith('初步统计') else '乘用车'
                        logger.info(f"✓ 找到{prefix_type}段落")
                        break
            
            if not pv_paragraph:
                logger.warning("未找到初步统计/乘用车段落，可能页面结构已变化")
                return []
            
            # 【步骤4】处理乘用车文本，应用替换规则
            processed_text = self._process_pv_text(pv_paragraph)
            
            # 构建结果（使用详情页 URL）
            result = [{
                "链接": target_link,
                "正文": processed_text,
                "source": self.site_name
            }]
            
            logger.info(f"成功抓取零售数据")
            logger.info(f"正文内容:\n{processed_text}")
            print(f"[RetailAdapter] ✓ 成功抓取零售数据")
            return result
                
        except Exception as e:
            logger.error(f"抓取零售数据失败: {e}", exc_info=True)
            print(f"[RetailAdapter] ✗ 抓取失败: {e}")
            return []
    
    def _add_data_markers(self, text):
        """
        为文本中的数据添加标注符号
        
        标注规则：
        - [[p:数值]] - 具体数量（如：53.4万辆、763.3万辆）
        - [[d:下降X%]] - 同比下降/负增长
        - [[u:增长X%]] - 环比增长/正增长
        
        Args:
            text: 原始文本
            
        Returns:
            带标注的文本
        """
        import re
        
        # 匹配模式：数字+万+辆（具体数值）
        # 例如：91.3万辆、801.2万辆、99.9万辆、1,118.5万辆
        value_pattern = r'(\d{1,3}(?:,\d{3})*(?:\.\d+)?万辆)'
        text = re.sub(value_pattern, r'[[p:\1]]', text)
        
        # 匹配模式：同比下降X% （去除"同比去年6月"等时间描述）
        # 例如：同比去年6月同期下降23% -> [[d:下降23%]]
        #      同比下降20% -> [[d:下降20%]]
        # 注意：需要先去除"去年同期"后再匹配
        decline_pattern = r'(?:同比(?:去年\d+月)?同期?)?(下降\d+(?:\.\d+)?%)'
        text = re.sub(decline_pattern, r'[[d:\1]]', text)
        
        # 匹配模式：环比增长X%
        # 例如：环比增长7%、环比增长9%
        increase_pattern = r'(环比增长\d+(?:\.\d+)?%)'
        text = re.sub(increase_pattern, r'[[u:\1]]', text)
        
        return text
    
    def _process_pv_text(self, text):
        """
        处理乘用车文本，应用替换规则
        
        规则：
        1. 选取"乘用车："字段的所有文字
        2. 去除"去年同期"字段
        3. 将"较上月同期"替换为"环比"
        4. 整段拆分为两行，零售句一行，批发句一行（通过\n换行）
        5. 为数据添加标注符号 [[p:...]], [[d:...]], [[u:...]]
        
        Args:
            text: 原始文本（以"乘用车："开头）
            
        Returns:
            处理后的字符串（带数据标注）
        """
        # 去掉"乘用车："前缀
        if text.startswith('乘用车：'):
            text = text[4:]  # 去掉"乘用车："
        
        # 去除"去年同期"
        text = text.replace('去年同期', '')
        
        # 将"较上月同期"替换为"环比"
        text = text.replace('较上月同期', '环比')
        
        # 按分号分割句子
        sentences = text.split('；')
        
        # 过滤空句子并清理空格
        sentences = [s.strip() for s in sentences if s.strip()]
        
        # 应该有两句话：零售和批发
        if len(sentences) >= 2:
            # 第一句是零售，第二句是批发
            retail_line = sentences[0].strip() + '；'
            wholesale_line = sentences[1].strip() + '。'
            
            result = f"{retail_line}\n{wholesale_line}"
            
            # 为数据添加标注符号
            result = self._add_data_markers(result)
            
            return result
        else:
            # 如果只有一句，直接返回
            return text
    
    def run(self) -> List[Dict]:
        """
        执行完整的爬取流程
        
        Returns:
            零售数据列表
        """
        logger.info(f"开始爬取站点: {self.site_name}")
        
        # 直接执行抓取（日期验证在 crawl() 中进行）
        results = self.crawl()
        logger.info(f"站点 {self.site_name} 爬取完成，共获取 {len(results)} 条数据")
        return results
