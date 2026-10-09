"""
HTML解析模块
负责从网页中提取新闻信息
"""
import logging
import re
import json
from typing import Optional, List, Dict
from bs4 import BeautifulSoup
from models import Article
from utils import normalize_url

logger = logging.getLogger(__name__)


class NewsParser:
    """新闻页面解析器"""
    
    def __init__(self, base_url: str = "http://www.cnautonews.com"):
        """
        初始化解析器
        
        Args:
            base_url: 网站基础URL
        """
        self.base_url = base_url
    
    def parse_js_article_list(self, js_content: str) -> List[Dict]:
        """
        解析JS文件中的新闻列表数据
        
        Args:
            js_content: JS文件内容
        
        Returns:
            包含新闻数据的字典列表
        """
        articles = []
        
        try:
            # 提取MI4_PAGE_ARTICLE数组的内容
            # 匹配 var MI4_PAGE_ARTICLE = [...]
            pattern = r'var\s+MI4_PAGE_ARTICLE\s*=\s*(\[[\s\S]*\])'
            match = re.search(pattern, js_content)
            
            if not match:
                logger.warning("未在JS文件中找到MI4_PAGE_ARTICLE数据")
                logger.debug(f"JS文件前500字符: {js_content[:500]}")
                return articles
            
            json_str = match.group(1)
            
            # 尝试解析JSON
            try:
                data_list = json.loads(json_str)
            except json.JSONDecodeError as e:
                logger.error(f"JSON解析失败: {str(e)}")
                # 尝试修复常见的JSON格式问题
                json_str = json_str.replace("'", '"')
                try:
                    data_list = json.loads(json_str)
                except:
                    logger.error("JSON修复后仍然解析失败")
                    return articles
            
            # 转换为标准格式
            for item in data_list:
                if not isinstance(item, dict):
                    continue
                
                article_data = {
                    'title': item.get('title', ''),
                    'url': item.get('url', ''),
                    'publish_time': item.get('pub_date', ''),
                    'author': item.get('miRespAuthor', '') or item.get('pubAuthor', ''),
                    'content': item.get('miContentTxt', ''),
                    'summary': item.get('miSummary', '')
                }
                
                # 只添加有标题和URL的有效文章
                if article_data['title'] and article_data['url']:
                    articles.append(article_data)
            
            logger.info(f"从JS文件中解析到 {len(articles)} 条新闻")
            
        except Exception as e:
            logger.error(f"解析JS文件失败: {str(e)}")
        
        return articles
    
    def parse_js_index_map(self, js_content: str) -> Dict[str, str]:
        """
        解析索引JS文件，获取日期到数据文件的映射
        
        Args:
            js_content: 索引JS文件内容
        
        Returns:
            日期到文件名的映射字典
        """
        date_mapping = {}
        
        try:
            # 匹配 PAGE_INDEX_MAP 或 PAGE_INDEX_MAP157
            pattern = r'PAGE_INDEX_MAP\d*\s*=\s*({[^}]+})'
            match = re.search(pattern, js_content)
            
            if not match:
                logger.warning("未找到PAGE_INDEX_MAP数据")
                return date_mapping
            
            map_str = match.group(1)
            
            # 提取所有 mi4_sub_articles_YYYYMMDD.js 文件名
            file_pattern = r'mi4_sub_articles_(\d{8})\.js'
            files = re.findall(file_pattern, map_str)
            
            for date_str in files:
                # 日期格式: 20260424
                if date_str not in date_mapping.values():
                    filename = f"mi4_sub_articles_{date_str}.js"
                    date_mapping[date_str] = filename
            
            logger.info(f"从索引文件中找到 {len(date_mapping)} 个日期的数据文件")
            
        except Exception as e:
            logger.error(f"解析索引文件失败: {str(e)}")
        
        return date_mapping
    
    def parse_search_results(self, html_content: str) -> List[Dict[str, str]]:
        """
        解析搜索结果页面，提取新闻列表
        
        Args:
            html_content: HTML内容
        
        Returns:
            包含标题和URL的字典列表
        """
        soup = BeautifulSoup(html_content, 'html.parser')
        articles = []
        
        # 尝试多种可能的选择器来查找新闻链接
        # 策略1: 查找所有包含 /guonei/ 或 /detail/ 等路径的链接
        links = soup.find_all('a', href=True)
        
        for link in links:
            href = link.get('href', '')
            title = link.get_text(strip=True)
            
            # 过滤有效新闻链接（排除首页、分类页等）
            if not title or len(title) < 5:
                continue
            
            # 跳过非新闻链接
            skip_keywords = ['搜索', '登录', '注册', '首页', '导航', 'javascript']
            if any(keyword in title for keyword in skip_keywords):
                continue
            
            # 检查是否为新闻详情页链接
            if self._is_article_url(href):
                full_url = normalize_url(self.base_url, href)
                articles.append({
                    'title': title,
                    'url': full_url
                })
        
        logger.info(f"从搜索结果中提取到 {len(articles)} 条新闻")
        return articles
    
    def parse_category_page(self, html_content: str) -> List[Dict[str, str]]:
        """
        解析分类页面，提取新闻列表
        
        Args:
            html_content: HTML内容
        
        Returns:
            包含标题和URL的字典列表
        """
        soup = BeautifulSoup(html_content, 'html.parser')
        articles = []
        
        # 查找所有a标签，过滤出新闻链接
        all_links = soup.find_all('a', href=True)
        
        for link in all_links:
            href = link.get('href', '')
            title = link.get_text(strip=True)
            
            # 基本过滤
            if not title or len(title) < 5:
                continue
            
            # 跳过非新闻链接
            skip_keywords = ['搜索', '登录', '注册', '首页', '导航', 'javascript', '#']
            if any(keyword in href or keyword in title for keyword in skip_keywords):
                continue
            
            # 检查是否为文章详情页链接
            if self._is_article_url(href):
                full_url = normalize_url(self.base_url, href)
                # 去重
                if not any(a['url'] == full_url for a in articles):
                    articles.append({
                        'title': title,
                        'url': full_url
                    })
        
        logger.info(f"从分类页面提取到 {len(articles)} 条新闻")
        return articles
    
    def parse_article_detail(self, html_content: str, url: str) -> Optional[Article]:
        """
        解析新闻详情页，提取完整文章信息
        
        Args:
            html_content: HTML内容
            url: 文章URL
        
        Returns:
            Article对象，解析失败返回None
        """
        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # 提取标题
            title = self._extract_title(soup)
            if not title:
                logger.warning(f"无法提取标题: {url}")
                return None
            
            # 提取发布时间
            publish_time = self._extract_publish_time(soup)
            
            # 提取作者
            author = self._extract_author(soup)
            
            # 提取正文
            content = self._extract_content(soup)
            
            article = Article(
                title=title,
                publish_time=publish_time,
                author=author,
                content=content,
                url=url
            )
            
            logger.info(f"成功解析文章: {title[:30]}...")
            return article
            
        except Exception as e:
            logger.error(f"解析文章详情失败: {url} - {str(e)}")
            return None
    
    def _is_article_url(self, url: str) -> bool:
        """
        判断URL是否为文章详情页
        
        Args:
            url: URL字符串
        
        Returns:
            True表示是文章URL
        """
        if not url:
            return False
        
        # 排除非文章页面
        exclude_patterns = [
            '/search.html',
            '/index.html',
            'javascript:',
            '#',
            '.pdf',
            '.doc',
            '/list_',  # 列表页
        ]
        
        for pattern in exclude_patterns:
            if pattern in url:
                return False
        
        # 文章URL通常包含数字ID或特定路径
        article_indicators = ['/guonei/', '/detail/', '/news/', '/article/']
        return any(indicator in url for indicator in article_indicators)
    
    def _extract_title(self, soup: BeautifulSoup) -> Optional[str]:
        """提取文章标题"""
        # 尝试多种选择器
        selectors = [
            'h1.article-title',
            'h1.title',
            'h1',
            'div.article-title h1',
            'meta[property="og:title"]',
        ]
        
        for selector in selectors:
            if selector.startswith('meta'):
                meta = soup.find('meta', property='og:title')
                if meta and meta.get('content'):
                    return meta['content'].strip()
            else:
                element = soup.select_one(selector)
                if element and element.get_text(strip=True):
                    return element.get_text(strip=True)
        
        return None
    
    def _extract_publish_time(self, soup: BeautifulSoup) -> Optional[str]:
        """提取发布时间"""
        # 尝试多种选择器
        selectors = [
            'span.publish-time',
            'span.time',
            'div.article-info span',
            'meta[property="article:published_time"]',
        ]
        
        for selector in selectors:
            if selector.startswith('meta'):
                meta = soup.find('meta', property='article:published_time')
                if meta and meta.get('content'):
                    return meta['content'].strip()
            else:
                elements = soup.select(selector)
                for elem in elements:
                    text = elem.get_text(strip=True)
                    # 匹配时间格式：2026-04-23 或 2026年04月23日
                    if any(char.isdigit() for char in text) and len(text) > 5:
                        if '年' in text or '-' in text or '/' in text:
                            return text
        
        # 如果以上方法都失败，尝试从HTML中用正则表达式提取第一个日期
        import re
        html_text = str(soup)
        date_match = re.search(r'(\d{4}-\d{2}-\d{2})', html_text)
        if date_match:
            return date_match.group(1)
        
        return None
    
    def _extract_author(self, soup: BeautifulSoup) -> Optional[str]:
        """提取作者信息"""
        # 尝试多种选择器
        selectors = [
            'span.author',
            'span.writer',
            'div.article-info span.author',
            'meta[name="author"]',
        ]
        
        for selector in selectors:
            if selector.startswith('meta'):
                meta = soup.find('meta', attrs={'name': 'author'})
                if meta and meta.get('content'):
                    return meta['content'].strip()
            else:
                element = soup.select_one(selector)
                if element:
                    text = element.get_text(strip=True)
                    if text and len(text) < 50:  # 作者名通常较短
                        # 去除"作者："等前缀
                        for prefix in ['作者：', '作者:', '记者：', '记者:']:
                            if text.startswith(prefix):
                                text = text[len(prefix):]
                        return text.strip()
        
        return None
    
    def _extract_content(self, soup: BeautifulSoup) -> Optional[str]:
        """提取正文内容"""
        # 尝试多种选择器定位正文区域
        content_selectors = [
            'div.article-content',
            'div.content',
            'div.article-body',
            'div.news-content',
            'div.post-content',
            'article',
        ]
        
        content_div = None
        for selector in content_selectors:
            content_div = soup.select_one(selector)
            if content_div:
                break
        
        if not content_div:
            # 如果找不到特定容器，尝试查找包含最多段落的div
            divs = soup.find_all('div')
            max_p_count = 0
            for div in divs:
                p_count = len(div.find_all('p'))
                if p_count > max_p_count:
                    max_p_count = p_count
                    content_div = div
        
        if content_div:
            # 提取纯文本
            paragraphs = content_div.find_all('p')
            if paragraphs:
                texts = [p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True)]
                content = '\n'.join(texts)
                return content if len(content) > 20 else None
        
        return None
