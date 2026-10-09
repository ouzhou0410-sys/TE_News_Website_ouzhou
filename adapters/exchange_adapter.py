"""
汇率数据适配器
抓取USD/CNY汇率数据（收盘、涨跌幅）
特点：不需要AI总结，直接推送数据库
"""
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from workflow_utils.logger import logger


class ExchangeAdapter:
    """汇率数据适配器（独立实现，不继承 BaseSiteAdapter）
    
    抓取数据源：
    USD/CNY汇率实时数据 (shishihuilv.com)
    """
    
    def __init__(self, keywords: List[str] = None, max_articles: int = 100, 
                 min_date: str = None, date_mode: str = "yesterday"):
        # 汇率数据不需要关键词筛选
        self.keywords = keywords or []
        self.max_articles = max_articles
        self.min_date = min_date
        self.date_mode = date_mode
        self.site_name = "exchange"
        self.timeout = 30
        
    def crawl(self) -> List[Dict]:
        """
        抓取实时汇率数据
        
        Returns:
            汇率数据列表
        """
        logger.info(f"开始抓取汇率数据")
        
        try:
            # 抓取USD/CNY汇率数据
            exchange_data = self._get_usd_cny_rate()
            
            # 检查是否获取成功
            if exchange_data is not None:
                result = [{
                    "日期": exchange_data["date"],  # 直接使用网站上的更新日期
                    "收盘": exchange_data["rate"],   # 只保留汇率值，去掉涨跌幅
                    "source": "exchange"  # 添加来源标识，用于主程序筛选
                }]
                logger.info(f"成功抓取汇率数据: {result}")
                return result
            else:
                logger.error("汇率数据获取失败")
                return []
                
        except Exception as e:
            logger.error(f"抓取汇率数据失败: {e}", exc_info=True)
            return []
    
    def run(self) -> List[Dict]:
        """
        执行完整的爬取流程（兼容 BaseSiteAdapter 接口）
        
        Returns:
            汇率数据列表
        """
        logger.info(f"开始爬取站点: {self.site_name}")
        results = self.crawl()
        logger.info(f"站点 {self.site_name} 爬取完成，共获取 {len(results)} 条数据")
        return results
    
    def _get_usd_cny_rate(self) -> Optional[Dict]:
        """
        从 shishihuilv.com 获取USD/CNY汇率数据
        
        Returns:
            包含汇率值和更新日期的字典，失败返回 None
        """
        try:
            url = "https://www.shishihuilv.com/"
            logger.info(f"抓取USD/CNY汇率: {url}")
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            }
            
            response = requests.get(url, headers=headers, timeout=self.timeout)
            response.encoding = 'utf-8'
            
            if response.status_code != 200:
                logger.error(f"汇率页面请求失败: {response.status_code}")
                return None
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 提取汇率值：查找 <p class="to"> 标签
            to_p = soup.find('p', class_='to')
            if not to_p:
                logger.error("未找到汇率值标签 <p class='to'>")
                return None
            
            # 提取汇率数字（格式如："6.771 人民币（CNY）"）
            to_text = to_p.get_text().strip()
            logger.info(f"汇率文本: {to_text}")
            
            # 提取数字部分
            import re
            rate_match = re.search(r'([\d.]+)', to_text)
            if not rate_match:
                logger.error(f"无法从文本中提取汇率数字: {to_text}")
                return None
            
            rate_value = float(rate_match.group(1))
            logger.info(f"提取到汇率值: {rate_value}")
            
            # 提取更新时间：查找包含"更新时间:"的span标签
            update_time_span = None
            for span in soup.find_all('span'):
                span_text = span.get_text().strip()
                if '更新时间:' in span_text or '更新时间：' in span_text:
                    update_time_span = span
                    break
            
            if not update_time_span:
                logger.warning("未找到更新时间，使用当前时间")
                # 如果找不到更新时间，使用当前时间
                update_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            else:
                # 提取时间文本（格式如："更新时间: 2026-06-18 20:30:07"）
                time_text = update_time_span.get_text().strip()
                logger.info(f"更新时间文本: {time_text}")
                
                # 提取日期时间部分
                time_match = re.search(r'(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})', time_text)
                if time_match:
                    update_time = time_match.group(1)
                else:
                    # 尝试只提取日期
                    date_match = re.search(r'(\d{4}-\d{2}-\d{2})', time_text)
                    if date_match:
                        update_time = date_match.group(1)
                    else:
                        logger.warning("无法解析更新时间，使用当前时间")
                        update_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            # 只保留日期部分（YYYY-MM-DD）
            date_only = update_time[:10] if len(update_time) >= 10 else update_time
            
            logger.info(f"获取到USD/CNY汇率 - 日期: {date_only}, 汇率: {rate_value}")
            
            return {
                "rate": rate_value,
                "date": date_only
            }
                
        except Exception as e:
            logger.error(f"获取USD/CNY汇率失败: {e}", exc_info=True)
            return None
