"""OCX Parser module."""
import dataclasses
import re
from abc import ABC
from pathlib import Path
from typing import TypeVar

import lxml

# 3rd party imports
import lxml.etree
from loguru import logger
from xsdata.exceptions import ParserError
from xsdata.formats.dataclass.context import XmlContext, XmlContextError
from xsdata.formats.dataclass.parsers import XmlParser
from xsdata.formats.dataclass.parsers.config import ParserConfig
from xsdata.formats.dataclass.parsers.handlers import LxmlEventHandler

from ..exeptions import SourceError, XmlParserError
from .base_parser import IParser
from .dynamic_loader import DeclarationOfOcxImport, DynamicLoader
from .version import detect_schema_version

T = TypeVar("T")

class CurveList(list):
    """A binding's per-type curve list (``line3_d``, ``nurbs3_d``, …) that also
    carries ``document_order``: all curve children of the owning element (a
    ``CompositeCurve3D``, an ``OuterContour``, …), of every type, in document
    order.

    The bindings keep one list per curve type, so mixed Line/Arc/NURBS chains
    lose their order when bound. Some bindings use ``__slots__``, so the order
    is carried by the lists rather than by an attribute on the owner.
    """

    document_order: list


_CURVE_TAGS = frozenset({"Line3D", "CircumArc3D", "NURBS3D", "PolyLine3D",
                         "Circle3D", "CircumCircle3D", "Ellipse3D",
                         "CompositeCurve3D"})


class _CurveOrderXmlParser(XmlParser):
    """XmlParser that records the order of mixed curve children (see :class:`CurveList`)."""

    def end(self, queue, objects, qname, text, tail) -> bool:
        node = queue[-1]
        position = getattr(node, "position", None)
        curves = None
        if position is not None and len(objects) - position >= 2:
            children = [(q.rsplit("}", 1)[-1], v) for q, v in objects[position:]
                        if q is not None]
            curves = [v for tag, v in children if tag in _CURVE_TAGS]
            if len({tag for tag, _ in children if tag in _CURVE_TAGS}) < 2:
                curves = None  # single-type lists already keep document order
        result = super().end(queue, objects, qname, text, tail)
        if curves:
            obj = next((v for q, v in reversed(objects) if q is not None), None)
            if dataclasses.is_dataclass(obj):
                ids = {id(c) for c in curves}
                for f in dataclasses.fields(obj):
                    value = getattr(obj, f.name, None)
                    if isinstance(value, list) and any(id(v) in ids for v in value):
                        tagged = CurveList(value)
                        tagged.document_order = curves
                        setattr(obj, f.name, tagged)
        return result

class OcxVersion:
    """Find the schema version of an 3Docx XML model."""

    @staticmethod
    def get_version(model: Path) -> str:
        """
        The schema version of the model.
        Args:
            model: The source file path or uri

        Returns:
            The schema version of the 3Docx XML model, or ``"NA"`` if none is declared.
        """
        try:
            content = model.read_text(encoding="utf-8")
        except OSError as e:
            raise SourceError(f"Cannot read {model}: {e}") from e
        return detect_schema_version(content) or "NA"

class OcxParser(IParser, ABC):
    """OcxParser class for 3Docx XML files.

    Args:
        fail_on_unknown_properties: Don't bail out on unknown properties.
        fail_on_unknown_attributes: Don't bail out on unknown attributes
        fail_on_converter_warnings: bool = Convert warnings to exceptions

    """

    def __init__(
            self,
            fail_on_unknown_properties: bool = False,
            fail_on_unknown_attributes: bool = False,
            fail_on_converter_warnings: bool = False,
    ):
        self._context = XmlContext()
        self._parser_config = ParserConfig(
            fail_on_unknown_properties=fail_on_unknown_properties,
            fail_on_unknown_attributes=fail_on_unknown_attributes,
            fail_on_converter_warnings=fail_on_converter_warnings,
        )

    def parse(self, xml_file: str) -> T:
        """Parse a 3Docx XML model from file and return the root dataclass.
        The OCX schema version is retrieved from the OCX file and the correct OCX data bindings are dynamically loaded.

        Args:
            xml_file: The 3Docx xml file or url to parse.

        Returns:
            The root dataclass instance of the parsed 3Docx XML.
        """
        try:
            file_path = Path(xml_file)
            tree = lxml.etree.parse(xml_file)
            root = tree.getroot()
            version = OcxVersion.get_version(file_path)
            declaration = DeclarationOfOcxImport("ocx", version)
            # Load target schema version module
            ocx_module = DynamicLoader.import_module(declaration)
            ocx_parser = _CurveOrderXmlParser(
                handler=LxmlEventHandler,
                config=self._parser_config,
                context=self._context,
            )
            return ocx_parser.parse(root, ocx_module.OcxXml)
        except lxml.etree.XMLSyntaxError as e:
            logger.error(e)
            raise XmlParserError(e) from e
        except ImportError as e:
            logger.error(e)
            raise XmlParserError from e
        except XmlContextError as e:
            logger.error(e)
            raise XmlParserError from e
        except ParserError as e:
            logger.error(e)
            raise XmlParserError from e


    def parse_from_string(self, xml_str: str, declaration: DeclarationOfOcxImport) -> T:
        """Parse a 3Docx XML model from a string and return the OCX dataclass.

        Args:
            xml_str: The OCX XML string to parse.

        Returns:
            The OCX dataclass instance of the parsed OCX XML string.
        """
        try:
            # Load target schema version module (side effect: registers bindings)
            DynamicLoader.import_module(declaration)
            ocx_parser = _CurveOrderXmlParser(
                handler=LxmlEventHandler,
                config=self._parser_config,
                context=self._context,
            )
            # Import the class
            pattern = r'<ocx:(\w+)'
            match = re.search(pattern, xml_str)
            entity_name = match.group(1) if match else None
            if entity_name is not None:
                ocx_class = DynamicLoader.import_class(module_declaration=declaration, class_name=entity_name)
                return ocx_parser.from_string(xml_str, ocx_class)
            else:
                raise ValueError(f'The OCX XML is not a valid OCX model: {xml_str}')
        except lxml.etree.XMLSyntaxError as e:
            logger.error(e)
            raise XmlParserError(e) from e
        except ImportError as e:
            logger.error(e)
            raise XmlParserError from e
        except XmlContextError as e:
            logger.error(e)
            raise XmlParserError from e
        except ParserError as e:
            logger.error(e)
            raise XmlParserError from e
