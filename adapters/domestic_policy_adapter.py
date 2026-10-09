"""
国内政策数据适配器
抓取 https://www.cpcaauto.com/news.php?types=meeting&anid=47 上的政策内容
特点：不参与AI总结，直接推送数据库（类似 retail/exchange/commodities）
"""
import requests
import re
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from workflow_utils.logger import logger
from utils import DEFAULT_HEADERS


class DomesticPolicyAdapter:
    """国内政策数据适配器（独立实现，不继承 BaseSiteAdapter）"""
    
    def __init__(self, keywords: List[str] = None, max_articles: int = 100, 
                 min_date: str = None):
        # 政策数据不需要关键词筛选
        self.keywords = keywords or []
        self.max_articles = max_articles
        self.min_date = min_date
        self.site_name = "domestic_policy"
        self.timeout = 30
        
        # CPCA 经济与政策 URL（固定）
        self.base_url = "https://www.cpcaauto.com"
        self.report_url = f"{self.base_url}/news.php?types=meeting&anid=47"
        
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
        抓取国内政策数据（基于 min_date 验证日期）
        
        Returns:
            政策数据列表 [{"日期": "...", "分类": "...", "标题": "...", "摘要": "...", "url": "..."}]
        """
        logger.info(f"开始抓取 CPCA 国内政策数据")
        print(f"[DomesticPolicyAdapter] 开始抓取, min_date={self.min_date}")
        
        # 【关键】检查 min_date 是否设置
        expected_date = self._get_expected_date()
        if not expected_date:
            logger.warning("⚠️ min_date 未设置，无法验证日期，跳过抓取")
            print("[DomesticPolicyAdapter] ⚠️ min_date 未设置，跳过")
            return []
        
        logger.info(f"期望的日期: {expected_date}")
        print(f"[DomesticPolicyAdapter] 期望日期: {expected_date}")
        
        try:
            # 访问经济与政策页面
            logger.info(f"请求 URL: {self.report_url}")
            resp = self.session.get(self.report_url, timeout=self.timeout)
            resp.encoding = 'utf-8'
            
            logger.info(f"响应状态码: {resp.status_code}")
            print(f"[DomesticPolicyAdapter] 响应状态码: {resp.status_code}")
            
            if resp.status_code != 200:
                logger.error(f"请求失败: {resp.status_code}")
                print(f"[DomesticPolicyAdapter] 请求失败: {resp.status_code}")
                logger.debug(f"响应内容预览: {resp.text[:500]}")
                return []
            
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            # 【步骤1】从列表页找到匹配日期的文章链接
            list_div = soup.find('div', class_='list_d')
            if not list_div:
                logger.warning("未找到 <div class='list_d'> 列表区域")
                print("[DomesticPolicyAdapter] ⚠️ 未找到 <div class='list_d'> 列表区域")
                return []
            
            # 查找所有 <li class="q">
            items = list_div.find_all('li', class_='q')
            logger.info(f"在列表中找到 {len(items)} 个条目")
            print(f"[DomesticPolicyAdapter] 在列表中找到 {len(items)} 个条目")
            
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
                print(f"[DomesticPolicyAdapter] ️ 未找到日期为 {expected_date} 的文章")
                print(f"[DomesticPolicyAdapter] 页面上实际找到的日期: {found_dates}")
                return []
            
            # 【步骤2】访问文章详情页
            logger.info(f"访问文章详情页: {target_link}")
            detail_resp = self.session.get(target_link, timeout=self.timeout)
            detail_resp.encoding = 'utf-8'
            
            if detail_resp.status_code != 200:
                logger.error(f"详情页请求失败: {detail_resp.status_code}")
                return []
            
            detail_soup = BeautifulSoup(detail_resp.text, 'html.parser')
            
            # 【步骤3】在详情页中提取灰色框中的内容
            # 根据提供的HTML结构，灰色框是 <td style="background: rgb(215, 215, 215); ...">
            text_div = detail_soup.find('div', class_='text')
            gray_box_content = None
            
            if text_div:
                # 查找包含灰色背景的 td 元素
                gray_td = text_div.find('td', style=lambda s: s and 'rgb(215, 215, 215)' in s)
                if gray_td:
                    # 提取所有段落文本
                    paragraphs = gray_td.find_all(['p'])
                    content_parts = []
                    seen_texts = set()  # 用于去重
                    
                    for p in paragraphs:
                        # 提取纯文本并清理
                        text = p.get_text(strip=True)
                        # 移除开头的项目符号相关字符
                        text = re.sub(r'^[l•●○■□▪▫-]+\s*', '', text)
                        text = text.strip()
                        
                        # 去重：如果文本已经出现过，跳过
                        if text and text not in seen_texts:
                            seen_texts.add(text)
                            content_parts.append(text)
                    
                    if content_parts:
                        # 仿照 retail 的展现方式：每句话加；，最后一句加。
                        sentences = [s.strip() for s in content_parts if s.strip()]
                        if len(sentences) >= 2:
                            gray_box_content = '；'.join(sentences[:-1]) + '；' + sentences[-1] + '。'
                        elif len(sentences) == 1:
                            gray_box_content = sentences[0] + '。'
                        else:
                            gray_box_content = ''
                        logger.info(f"✓ 找到灰色框内容，共 {len(sentences)} 段")
            
            if not gray_box_content:
                logger.warning("未找到灰色框内容，可能页面结构已变化")
                return []
            
            # 【步骤4】构建结果
            result = [{
                "日期": expected_date,
                "分类": "国内政策/补贴",
                "标题": gray_box_content,
                "摘要": gray_box_content,
                "url": target_link,
                "source": self.site_name
            }]
            
            logger.info(f"成功抓取国内政策数据")
            logger.info(f"正文内容:\n{gray_box_content}")
            print(f"[DomesticPolicyAdapter] ✓ 成功抓取国内政策数据")
            return result
                
        except Exception as e:
            logger.error(f"抓取国内政策数据失败: {e}", exc_info=True)
            print(f"[DomesticPolicyAdapter] ✗ 抓取失败: {e}")
            return []
    
    def run(self) -> List[Dict]:
        """
        执行完整的爬取流程
        
        Returns:
            国内政策数据列表
        """
        logger.info(f"开始爬取站点: {self.site_name}")
        
        # 直接执行抓取（日期验证在 crawl() 中进行）
        results = self.crawl()
        logger.info(f"站点 {self.site_name} 爬取完成，共获取 {len(results)} 条数据")
        return results
