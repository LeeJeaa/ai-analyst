"""  
PDF 解析服务
负责 PDF → Markdown → 财务数据提取
"""

import os
import re
import logging
from typing import Dict, List, Optional, Callable
from datetime import datetime
from pathlib import Path

from ..models.api_models import ParsedFinancialData
from ..services.exceptions import FileParseError

logger = logging.getLogger(__name__)


class PDFParserService:
    """PDF 解析服务"""
    
    # PDF 文件限制
    MAX_FILE_SIZE = 100 * 1024 * 1024  # 100MB
    MIN_FILE_SIZE = 1024  # 1KB
    ALLOWED_EXTENSIONS = {'.pdf'}
    
    def validate_pdf(self, file_path: str) -> Dict:
        """
        验证 PDF 文件
        
        Args:
            file_path: PDF 文件路径
            
        Returns:
            验证结果字典
            {
                "valid": True/False,
                "file_size": 文件大小,
                "page_count": 页数,
                "is_encrypted": 是否加密,
                "errors": [错误列表]
            }
            
        Raises:
            FileParseError: 验证失败
        """
        errors = []
        file_path = Path(file_path)
        
        # 1. 检查文件是否存在
        if not file_path.exists():
            raise FileParseError(f"文件不存在: {file_path}")
        if not file_path.is_file():
            errors.append(f"PDF path is not a regular file: {file_path}")
        
        # 2. 检查文件扩展名
        if file_path.suffix.lower() not in self.ALLOWED_EXTENSIONS:
            errors.append(f"不支持的文件格式: {file_path.suffix}，仅支持 PDF")
        
        # 3. 检查文件大小
        file_size = file_path.stat().st_size
        if file_size < self.MIN_FILE_SIZE:
            errors.append(f"文件太小: {file_size} 字节，最小 {self.MIN_FILE_SIZE} 字节")
        if file_size > self.MAX_FILE_SIZE:
            errors.append(f"文件太大: {file_size / 1024 / 1024:.2f} MB，最大 {self.MAX_FILE_SIZE / 1024 / 1024:.0f} MB")

        try:
            with file_path.open("rb") as handle:
                header = handle.read(5)
                if file_size > 4096:
                    handle.seek(-4096, os.SEEK_END)
                else:
                    handle.seek(0)
                trailer = handle.read()
        except OSError as exc:
            errors.append(f"PDF file cannot be read safely: {exc}")
            header = b""
            trailer = b""

        if header != b"%PDF-":
            errors.append("PDF magic header is invalid")
        if b"%%EOF" not in trailer:
            errors.append("PDF EOF trailer is missing")
        if errors:
            raise FileParseError(f"PDF 验证失败: {'; '.join(errors)}")
        
        # 4. 尝试打开 PDF 检查是否损坏或加密
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(str(file_path))
            
            # 检查是否加密
            is_encrypted = doc.is_encrypted
            if is_encrypted:
                errors.append("PDF 文件已加密，请先解密")
            
            # 获取页数
            page_count = len(doc)
            if page_count == 0:
                errors.append("PDF 文件没有页面")
            
            doc.close()
            
            if errors:
                raise FileParseError(f"PDF 验证失败: {'; '.join(errors)}")
            
            return {
                "valid": True,
                "file_size": file_size,
                "page_count": page_count,
                "is_encrypted": is_encrypted,
                "errors": []
            }
            
        except FileParseError:
            raise
        except Exception as e:
            errors.append(f"PDF 文件损坏或格式错误: {e}")
            raise FileParseError(f"PDF 验证失败: {'; '.join(errors)}")

    async def parse_pdf(
        self,
        file_path: str,
        file_id: str,
        progress_callback: Optional[Callable] = None,
        source_filename: Optional[str] = None,
    ) -> ParsedFinancialData:
        """
        解析 PDF 财报
        
        Args:
            file_path: PDF 文件路径
            file_id: 文件唯一标识
            progress_callback: 进度回调函数 callback(step, message, progress)
            
        Returns:
            ParsedFinancialData
            
        Raises:
            FileParseError: 解析失败
        """
        parsing_log: List[str] = []
        
        # 0. 验证 PDF 文件
        if progress_callback:
            progress_callback("validating", "验证 PDF 文件...", 10)
        
        validation = self.validate_pdf(file_path)
        parsing_log.append(f"PDF 验证通过: {validation['page_count']} 页, {validation['file_size'] / 1024:.1f} KB")
        
        if progress_callback:
            progress_callback("validated", f"PDF 验证通过 ({validation['page_count']} 页)", 20)
        
        # Step 1: PDF → Markdown
        try:
            if progress_callback:
                progress_callback("converting", "PDF 转 Markdown...", 30)
            
            md_text = self._pdf_to_markdown(file_path)
            parsing_log.append(f"PDF 转换完成, Markdown 长度: {len(md_text)}")
            
            if progress_callback:
                progress_callback("converted", f"Markdown 转换完成 ({len(md_text)} 字符)", 50)
        except Exception as e:
            raise FileParseError(f"PDF 转 Markdown 失败: {e}")
        
        # Step 2: 从文件名推断元数据
        basename = os.path.basename(source_filename or file_path)
        metadata = self._infer_metadata_from_filename(basename)
        parsing_log.append(f"推断元数据: {metadata}")
        
        # Step 3: 从 Markdown 提取财务数据
        try:
            if progress_callback:
                progress_callback("extracting", "提取财务数据...", 60)
            
            from ..parsers.md_parser import extract_financial_report
            
            target_year = str(metadata.get("report_year", datetime.now().year))
            result = extract_financial_report(md_text, metadata, target_year)
            
            if result:
                parsing_log.append(f"成功提取 {len(result)} 个字段")
                
                # 提取数值型字段
                extracted_data = {}
                metric_keys = [
                    "revenue", "operating_cost", "gross_profit", "operating_profit",
                    "net_profit", "total_assets", "current_assets", "total_liabilities",
                    "current_liabilities", "total_equity", "operating_cash_flow",
                    "investing_cash_flow", "financing_cash_flow", "gross_margin",
                    "net_margin", "roe", "roa", "debt_ratio", "current_ratio",
                ]
                for key in metric_keys:
                    if key in result and result[key] is not None:
                        extracted_data[key] = float(result[key])
                
                confidence = min(len(extracted_data) / 10.0, 1.0)
                parsing_log.append(f"置信度: {confidence:.2f}")
                
                if progress_callback:
                    progress_callback("extracted", f"提取 {len(extracted_data)} 个指标，置信度 {confidence:.0%}", 90)
                
                return ParsedFinancialData(
                    file_id=file_id,
                    company_name=result.get("company_name"),
                    company_code=result.get("company_code"),
                    report_year=result.get("report_year"),
                    report_period=result.get("report_period"),
                    extracted_data=extracted_data,
                    confidence_score=round(confidence, 2),
                    parsing_log=parsing_log,
                )
            else:
                parsing_log.append("md_parser 未提取到数据")
                if progress_callback:
                    progress_callback("no_data", "未提取到财务数据", 90)
                return ParsedFinancialData(
                    file_id=file_id,
                    company_name=None,
                    company_code=None,
                    report_year=None,
                    report_period=None,
                    extracted_data={},
                    confidence_score=0.0,
                    parsing_log=parsing_log,
                )
        except FileParseError:
            raise
        except Exception as e:
            parsing_log.append(f"解析异常: {e}")
            if progress_callback:
                progress_callback("error", f"解析失败: {e}", 100)
            raise FileParseError(f"财务数据提取失败: {e}")
        finally:
            if progress_callback:
                progress_callback("complete", "解析完成", 100)
    
    def _pdf_to_markdown(self, file_path: str) -> str:
        """使用 marker 将 PDF 转换为 Markdown"""
        try:
            from marker.converters.pdf import PdfConverter
            from marker.models import create_model_dict
            
            converter = PdfConverter(artifact_dict=create_model_dict())
            result = converter(file_path)
            return result.markdown
        except Exception as exc:
            # marker is optional and can fail at runtime if model dependencies are broken.
            logger.warning("marker PDF conversion failed; falling back to PyMuPDF: %s", exc)
            import fitz
            doc = fitz.open(file_path)
            text = ""
            for page in doc:
                text += page.get_text("text") + "\n"
            doc.close()
            return text
    
    def _infer_metadata_from_filename(self, filename: str) -> Dict:
        """从文件名推断公司名和年份"""
        metadata: Dict = {}
        
        # 匹配年份
        year_match = re.search(r"(20\d{2})", filename)
        if year_match:
            metadata["report_year"] = int(year_match.group(1))
        
        # 推断报告期
        if "半年" in filename or "H1" in filename.upper():
            metadata["report_period"] = 2
        elif "Q1" in filename.upper() or "一季" in filename:
            metadata["report_period"] = 1
        elif "Q3" in filename.upper() or "三季" in filename:
            metadata["report_period"] = 3
        elif "年报" in filename or "annual" in filename.lower():
            metadata["report_period"] = 4
        
        # 公司名
        name_part = re.sub(r"(20\d{2}|年报|半年报|季报|\.pdf|\.md|_|-)", " ", filename).strip()
        if name_part:
            metadata["company_name"] = name_part.split()[0]
        
        return metadata


# 全局实例
pdf_parser_service = PDFParserService()
