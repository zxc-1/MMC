"""Write the VUV workbook directly from a verified MMC Run, with no Office runtime."""
import math
import os
import re
import tempfile
from collections import defaultdict
from html import escape
from itertools import groupby
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from measurement import reporting
from measurement.calibration_trace import for_attempt, describe
from measurement.quality import MIN_RELATIVE_SIGNAL, boundary_checks


_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
_BASE = "http://schemas.openxmlformats.org"
_MAIN = _BASE + "/spreadsheetml/2006/main"
_REL = _BASE + "/officeDocument/2006/relationships"
_PKG = _BASE + "/package/2006"
_DRAW = _BASE + "/drawingml/2006"
_COLORS = ("007F79", "C05E30", "6864A6", "236EA2", "B53067")
_PLOTS = (("S", "E", "F"), ("P", "M", "N"), ("AVE", "Q", "R"))
_DELTA_PLOTS = (("S", "A", "D"), ("P", "I", "L"), ("AVE", "Q", "T"))
_FIRST = 6


def _text(value):
    plain = re.sub(r"[\x00-\x1f\ud800-\udfff\ufffe\uffff]", " ", str(value))
    return escape(re.sub(r"_(?=x[0-9a-f]{4}_)", "_x005F_", plain, flags=re.I))


def _label(address, value, style):
    if len(value) > 16383 and len(value.encode("utf-16-le")) > 65534:
        raise ValueError(f"{address} 文字超出 Excel 单元格长度限制，请缩短元数据")
    return (f'<c r="{address}" s="{style}" t="inlineStr">'
            f'<is><t xml:space="preserve">{_text(value)}</t></is></c>')


def _number(address, value, style=0, formula=None):
    # A literal gap also keeps Excel from plotting a missing measurement as zero.
    if value is None:
        return ""
    expr = f"<f>{escape(formula, quote=False)}</f>" if formula else ""
    return f'<c r="{address}" s="{style}">{expr}<v>{value}</v></c>'


def _row(n, cells, height=None):
    attrs = f' ht="{height}" customHeight="1"' if height else ""
    return f'<row r="{n}"{attrs}>' + "".join(cells) + "</row>"


def _styles():
    fonts = [(10, "17324A", False), (15, "FFFFFF", True), (10, "FFFFFF", True),
             (10, "075E5C", True), (10, "894015", True), (10, "51478B", True)]
    fills = ["183B55", "EAF1F6", "007F79", "C05E30", "6864A6", "E6F5F3",
             "FCF0E9", "F0EDFC", "9A430D"]
    # Each record gives font, fill, number format and horizontal alignment.
    formats = [(0, 0, 0, "right"), (1, 2, 0, "left"), (0, 3, 0, "left"),
               (2, 4, 0, "center"), (2, 5, 0, "center"), (2, 6, 0, "center"),
               (0, 0, 164, "right"), (3, 7, 165, "right"), (4, 8, 165, "right"),
               (5, 9, 165, "right"), (1, 10, 0, "left"), (0, 0, 0, "left")]
    font_xml = "".join(
        f'<font>{"<b/>" if bold else ""}<sz val="{size}"/><color rgb="FF{color}"/>'
        '<name val="Microsoft YaHei"/></font>' for size, color, bold in fonts)
    fill_xml = "".join(f'<fill><patternFill patternType="solid"><fgColor rgb="FF{rgb}"/>'
                       '<bgColor indexed="64"/></patternFill></fill>' for rgb in fills)
    xf_xml = "".join(
        f'<xf fontId="{font}" fillId="{fill}" borderId="0" numFmtId="{num}" xfId="0" '
        'applyFont="1" applyFill="1" applyAlignment="1" applyNumberFormat="1">'
        f'<alignment horizontal="{align}" vertical="center" shrinkToFit="1"/></xf>'
        for font, fill, num, align in formats)
    return (f'<styleSheet xmlns="{_MAIN}"><numFmts count="2">'
            '<numFmt numFmtId="164" formatCode="0.000000E+00"/>'
            '<numFmt numFmtId="165" formatCode="0.0000"/></numFmts>'
            f'<fonts count="{len(fonts)}">{font_xml}</fonts><fills count="{len(fills)+2}">'
            '<fill><patternFill patternType="none"/></fill>'
            f'<fill><patternFill patternType="gray125"/></fill>{fill_xml}</fills>'
            '<borders count="1"><border/></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            f'<cellXfs count="{len(formats)}">{xf_xml}</cellXfs>'
            '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
            '</styleSheet>')


def _kind(run):
    if run["mode"] == "SIM":
        kind = "模拟数据"
    elif run.get("source") == "file":
        kind = "原始文件导入"
    else:
        kind = "仪器测量"
    if run.get("trial"):
        kind += "  ·  试测"
    return kind


def _header(run, angle, repeat, compare):
    recipe = run["recipe"]
    simulated = run["mode"] == "SIM"
    metric = "VUV − UV 对比" if compare else "VUV 反射率"
    title = f"  MMC   /   {metric}      {angle}°    第 {repeat} 次      ·      {_kind(run)}"
    yield _row(1, [_label("A1", title, 10 if simulated or run.get("trial") else 1)], 32)
    sample = f"  样品 {run['sample']}    ·    {run['size']}    ·    批次 {run.get('batch') or '未填'}"
    started = run.get("started") or run["created"]
    session = f"  机台 {run['machine']}    ·    操作员 {run['operator']}    ·    {started}"
    yield _row(2, [_label("A2", sample, 2), _label("I2", session, 2)], 21)
    method = f"  Recipe    {recipe['name']} v{recipe['version']}"
    reference = f"  Run    {run['id']}"
    if run.get("source_run"):
        reference += f"    ·    来源 Run {run['source_run']}"
    calibration = (run.get("profile") or {}).get("calibration_id")
    if calibration:
        reference += f"    ·    校准 {calibration}"
    yield _row(3, [_label("A3", method, 2), _label("I3", reference, 2)], 21)
    yield _row(4, [], 200)
    cells = []
    if compare:
        for style, (key, cols) in enumerate((("S", "ABCD"), ("P", "IJKL"), ("AVE", "QRST")), 3):
            labels = ("波长 / nm", f"VUV {key} / %", f"UV {key} / %", "VUV − UV / 百分点")
            cells.extend(_label(c+"5", v, style) for c, v in zip(cols, labels))
        yield _row(5, cells, 25)
        return
    unit = "原值" if run.get("source") == "file" else "pA"
    for pol, cols, style in (("S", "ABCDEF", 3), ("P", "IJKLMN", 4)):
        labels = ("波长 / nm", f"Z 入射 / {unit}", f"F 反射 / {unit}", f"B 背景 / {unit}",
                  "波长 / nm", f"{pol} / %")
        cells.extend(_label(c+"5", v, style) for c, v in zip(cols, labels))
    cells.extend([_label("Q5", "波长 / nm", 5), _label("R5", "AVE / %", 5),
                  _label("T5", "波段 / nm", 5), _label("U5", "滤片", 5)])
    yield _row(5, cells, 25)


def _data_row(n, point, signals, offset, band):
    _, _, _, nm, s, p, ave = point
    cells = []
    for pol, cols, value, style in (("S", "ABCDEF", s, 7), ("P", "IJKLMN", p, 8)):
        raw, z, f, b, wavelength, result = [f"{c}{n}" for c in cols]
        cells.append(_number(raw, nm))
        for address, role in zip((z, f, b), "ZFB"):
            cells.append(_number(address, signals[pol, role][offset][1], 6))
        threshold = f'MAX(ABS({z}),ABS({f}),ABS({b}))*{MIN_RELATIVE_SIGNAL:g}'
        rule = (f'IF(OR(COUNT({z}:{b})<>3,ABS({z}-{b})<={threshold}),"",'
                f'({f}-{b})/({z}-{b})*100)')
        cells.extend((_number(wavelength, nm, formula=raw), _number(result, value, style, rule)))
    rule = f'IF(COUNT(F{n},N{n})<>2,"",(F{n}+N{n})/2)'
    cells.extend((_number(f"Q{n}", nm, formula=f"E{n}"), _number(f"R{n}", ave, 9, rule),
                  _label(f"T{n}", f"{band[0]}–{band[1]}", 11),
                  _label(f"U{n}", band[3] if len(band) > 3 else "", 11)))
    return _row(n, cells)


def _comparison_row(n, point, original):
    cells = []
    for index, cols in enumerate(("ABCD", "IJKL", "QRST")):
        nm, vuv, uv, delta = [f"{c}{n}" for c in cols]
        _, source_x, source_y = _PLOTS[index]
        left, right, difference = point[4+index], point[7+index], point[10+index]
        link = f"'{original}'!{source_y}{n}"
        cells.extend((
            _number(nm, point[3], formula=f"'{original}'!{source_x}{n}"),
            _number(vuv, left, 7+index, f'IF(ISNUMBER({link}),{link},"")'),
            _number(uv, right, 7+index),
            _number(delta, difference, 7+index, f'IF(COUNT({vuv},{uv})<>2,"",{vuv}-{uv})'),
        ))
    return _row(n, cells)


def _trace(entries, run, groups):
    missing = sum(row[6] is None for _, _, rows in groups for row in rows)
    if missing:
        yield f"  信号不足或无效 · {missing} 个波长点缺少有效 AVE，原读数已保留", 10
    for _, review, message in boundary_checks(row for _, _, rows in groups for row in rows):
        yield "  " + message, 10 if review else 2
    yield "  采集追溯    /    仅列出本次报告采用的记录", 1
    for i, step, choice in entries:
        role = step["role"]
        source = choice.get("original") or choice.get("path", "")
        number = choice.get("scan", i+1)
        label = (f"  Scan {number}   ·   {step['pol']} 态   ·   波段 {step['band']+1}"
                 f"   ·   {role} {reporting.ROLE[role]}   ·   {source}   ·   采用 {choice['id']}")
        if choice.get("log"):
            label += f"   ·   {choice['log']} 第 {choice.get('line', '–')} 行"
        if choice.get("max_nm_error"):
            label += f"   ·   最大波长偏差 {choice['max_nm_error']:.6g} nm"
        yield label, 2
        cal = for_attempt(run, choice)
        if cal:
            yield "  " + describe(cal), 11
        yield "  SHA-256    " + choice["sha256"], 11
        if choice.get("source_sha256") and choice["source_sha256"] != choice["sha256"]:
            yield "  来源 SHA-256    " + choice["source_sha256"], 11


def _worksheet(run, section, groups, signals, entries, original):
    widths = ([15, 20, 20, 25, 2, 2, 2, 2]*2 + [15, 20, 20, 25, 2] if original else
              [12, 16, 16, 16, 12, 13, 2, 2]*2 + [14, 16, 3, 23, 28])
    yield (f'<worksheet xmlns="{_MAIN}" xmlns:r="{_REL}"><sheetPr><pageSetUpPr fitToPage="1"/>'
           '</sheetPr><sheetViews><sheetView showGridLines="0" zoomScale="80" workbookViewId="0">'
           '<pane ySplit="5" topLeftCell="A6" activePane="bottomLeft" state="frozen"/>'
           '</sheetView></sheetViews><sheetFormatPr defaultRowHeight="17"/><cols>')
    for i, width in enumerate(widths, 1):
        yield f'<col min="{i}" max="{i}" width="{width}" customWidth="1"/>'
    yield "</cols><sheetData>"
    yield from _header(run, *section, compare=bool(original))
    for band, start, points in groups:
        if original:
            for offset, point in enumerate(points):
                yield _comparison_row(start + offset, point, original)
            continue
        setting = run["recipe"]["bands"][band]
        raw = signals[section + (band,)]
        for offset, point in enumerate(points):
            yield _data_row(start + offset, point, raw, offset, setting)
    merges = ["A1:U1", "A2:H2", "I2:U2", "A3:H3", "I3:U3"]
    trace_start = groups[-1][1] + len(groups[-1][2]) + 1
    comments = ([("  按同波长比较，缺测处留空。VUV 原值和采集记录见工作表 " + original, 2)]
                if original else _trace(entries, run, groups))
    for n, (line, style) in enumerate(comments, trace_start):
        merges.append(f"A{n}:U{n}")
        yield _row(n, [_label(f"A{n}", line, style)], 28 if style == 1 else 19)
    yield f'</sheetData><mergeCells count="{len(merges)}">'
    yield from (f'<mergeCell ref="{ref}"/>' for ref in merges)
    footer = f"&LMMC   /   {_kind(run)}&CRun    {run['id']}&R&A     ·     &P / &N"
    yield ('</mergeCells><pageMargins left="0.25" right="0.25" top="0.35" bottom="0.45" '
           'header="0.15" footer="0.15"/><pageSetup paperSize="8" orientation="landscape" '
           'fitToWidth="1" fitToHeight="0"/>'
           f'<headerFooter><oddFooter>{_text(footer)}</oddFooter></headerFooter>'
           '<drawing r:id="rId1"/></worksheet>')


def _drawing():
    def anchor(tag, col, row):
        return (f'<xdr:{tag}><xdr:col>{col}</xdr:col><xdr:colOff>0</xdr:colOff>'
                f'<xdr:row>{row}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:{tag}>')

    yield (f'<xdr:wsDr xmlns:xdr="{_DRAW}/spreadsheetDrawing" xmlns:c="{_DRAW}/chart" '
           f'xmlns:a="{_DRAW}/main" xmlns:r="{_REL}">')
    for i, (left, right) in enumerate(((0, 7), (8, 15), (16, 21)), 1):
        yield '<xdr:twoCellAnchor editAs="oneCell">' + anchor("from", left, 3) + anchor("to", right, 4)
        yield ('<xdr:graphicFrame><xdr:nvGraphicFramePr>'
               f'<xdr:cNvPr id="{i}" name="VUV {_PLOTS[i-1][0]}"/><xdr:cNvGraphicFramePr/>'
               '</xdr:nvGraphicFramePr><xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
               f'</xdr:xfrm><a:graphic><a:graphicData uri="{_DRAW}/chart"><c:chart r:id="rId{i}"/>'
               '</a:graphicData></a:graphic></xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor>')
    yield "</xdr:wsDr>"


def _title(text, size):
    return ('<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:r>'
            f'<a:rPr lang="zh-CN" sz="{size}" b="1"/><a:t>{_text(text)}</a:t>'
            '</a:r></a:p></c:rich></c:tx><c:overlay val="0"/></c:title>')


def _axis(axis, other, pos, title, minimum=None, maximum=None):
    limits = "" if minimum is None else f'<c:max val="{maximum}"/><c:min val="{minimum}"/>'
    grid = '<c:majorGridlines/>' if pos == "l" else ""
    return (f'<c:valAx><c:axId val="{axis}"/><c:scaling><c:orientation val="minMax"/>{limits}'
            f'</c:scaling><c:delete val="0"/><c:axPos val="{pos}"/>{grid}{_title(title, 1000)}'
            '<c:numFmt formatCode="General" sourceLinked="0"/><c:tickLblPos val="low"/>'
            f'<c:crossAx val="{other}"/><c:crosses val="min"/></c:valAx>')


def _references(tag, name, col, start, points, field):
    ref = f"'{name}'!${col}${start}:${col}${start+len(points)-1}"
    yield (f'<c:{tag}><c:numRef><c:f>{ref}</c:f><c:numCache><c:formatCode>General</c:formatCode>'
           f'<c:ptCount val="{len(points)}"/>')
    for i, point in enumerate(points):
        if point[field] is not None:
            yield f'<c:pt idx="{i}"><c:v>{point[field]}</c:v></c:pt>'
    yield f'</c:numCache></c:numRef></c:{tag}>'


def _chart(name, groups, plot, compare, kind):
    key, x, y = (_DELTA_PLOTS if compare else _PLOTS)[plot]
    metric = "VUV − UV" if compare else "VUV"
    title = f"{metric}   ·   {key}   ·   {name.removeprefix('UV ')}   ·   {kind}"
    marker = "circle" if compare else "none"
    yield (f'<c:chartSpace xmlns:c="{_DRAW}/chart" xmlns:a="{_DRAW}/main"><c:lang val="zh-CN"/>'
           f'<c:chart>{_title(title, 1200)}<c:plotArea><c:layout/>'
           '<c:scatterChart><c:scatterStyle val="line"/><c:varyColors val="0"/>')
    for band, start, points in groups:
        color = _COLORS[band % len(_COLORS)]
        label = f"{points[0][3]}–{points[-1][3]} nm"
        yield (f'<c:ser><c:idx val="{band}"/><c:order val="{band}"/><c:tx><c:v>{label}</c:v></c:tx>'
               f'<c:spPr><a:ln w="22225"><a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
               f'</a:ln></c:spPr><c:marker><c:symbol val="{marker}"/><c:size val="3"/></c:marker>')
        yield from _references("xVal", name, x, start, points, 3)
        yield from _references("yVal", name, y, start, points, (10 if compare else 4)+plot)
        yield '<c:smooth val="0"/></c:ser>'
    yield '<c:axId val="100"/><c:axId val="200"/></c:scatterChart>'
    yield _axis(100, 200, "b", "波长 (nm)", groups[0][2][0][3], groups[-1][2][-1][3])
    yield _axis(200, 100, "l", "差值 (百分点)" if compare else "反射率 (%)")
    yield '</c:plotArea><c:legend><c:legendPos val="b"/><c:overlay val="0"/></c:legend>'
    yield '<c:plotVisOnly val="1"/><c:dispBlanksAs val="gap"/></c:chart></c:chartSpace>'


def _relationships(items):
    edges = "".join(f'<Relationship Id="rId{i}" Type="{_REL}/{kind}" Target="{target}"/>'
                    for i, (kind, target) in enumerate(items, 1))
    return f'<Relationships xmlns="{_PKG}/relationships">{edges}</Relationships>'


def _workbook(names):
    tabs = "".join(f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>'
                   for i, name in enumerate(names, 1))
    headers = "".join(f'<definedName name="_xlnm.Print_Titles" localSheetId="{i}">'
                      f"'{name}'!$5:$5</definedName>" for i, name in enumerate(names))
    return (f'<workbook xmlns="{_MAIN}" xmlns:r="{_REL}"><bookViews><workbookView/>'
            f'</bookViews><sheets>{tabs}</sheets><definedNames>{headers}</definedNames>'
            '<calcPr calcMode="auto" fullCalcOnLoad="1"/></workbook>')


def _content_types(overrides):
    types = "".join(f'<Override PartName="/{path}" ContentType="application/vnd.openxmlformats-'
                    f'officedocument.{kind}+xml"/>' for path, kind in overrides)
    return (f'<Types xmlns="{_PKG}/content-types"><Default Extension="rels" '
            'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            f'<Default Extension="xml" ContentType="application/xml"/>{types}</Types>')


def _sheets(results, comparison):
    for compare, rows in ((False, results), (True, comparison)):
        if rows is None:
            continue
        for number, (section, values) in enumerate(groupby(rows, lambda r: r[:2]), 1):
            name = f"{str(section[0]).removesuffix('.0')}° · 第{section[1]}次"
            if len(name) > 28:  # Leave room for the UV prefix within Excel's 31 characters.
                name = f"测量 {number}"
            groups, row = [], _FIRST
            for band, items in groupby(values, lambda r: r[2]):
                points = list(items)
                groups.append((band, row, points))
                row += len(points)
            yield section, groups, name, compare


def _write_package(archive, run, results, signals, traces, comparison):
    overrides, names, workbook_links = [], [], []

    def part(path, xml, kind=None):
        if kind:
            overrides.append((path, kind))
        # Stream long scans. A valid plan can contain two million detector readings.
        with archive.open(path, "w") as output:
            output.write(_XML.encode())
            if isinstance(xml, str):
                output.write(xml.encode())
            else:
                for fragment in xml:
                    output.write(fragment.encode())

    part("_rels/.rels", _relationships([("officeDocument", "xl/workbook.xml")]))
    part("xl/styles.xml", _styles(), "spreadsheetml.styles")
    for i, (section, groups, base, compare) in enumerate(_sheets(results, comparison), 1):
        name = ("UV " if compare else "") + base
        names.append(name)
        data = _worksheet(run, section, groups, signals, traces[section], base if compare else None)
        part(f"xl/worksheets/sheet{i}.xml", data, "spreadsheetml.worksheet")
        workbook_links.append(("worksheet", f"worksheets/sheet{i}.xml"))
        part(f"xl/worksheets/_rels/sheet{i}.xml.rels",
             _relationships([("drawing", f"../drawings/drawing{i}.xml")]))
        part(f"xl/drawings/drawing{i}.xml", _drawing(), "drawing")
        chart_links = []
        for plot in range(len(_PLOTS)):
            chart = f"chart{(i-1)*len(_PLOTS)+plot+1}.xml"
            part("xl/charts/"+chart, _chart(name, groups, plot, compare, _kind(run)), "drawingml.chart")
            chart_links.append(("chart", "../charts/"+chart))
        part(f"xl/drawings/_rels/drawing{i}.xml.rels", _relationships(chart_links))
    workbook_links.append(("styles", "styles.xml"))
    part("xl/workbook.xml", _workbook(names), "spreadsheetml.sheet.main")
    part("xl/_rels/workbook.xml.rels", _relationships(workbook_links))
    part("[Content_Types].xml", _content_types(overrides))


def _selected(run, series):
    selected = run.get("selected") or []
    if len(selected) != len(series):
        raise ValueError("选定的采集记录数与扫描数不一致")
    seen, signals, traces = set(), defaultdict(dict), defaultdict(list)
    for i, (step, points, choice) in enumerate(zip(run["plan"], series, selected)):
        if (not choice or not choice.get("id") or choice["id"] in seen
                or choice.get("state", "valid") != "valid" or choice.get("index", i) != i
                or not re.fullmatch(r"[0-9a-fA-F]{64}", choice.get("sha256") or "")):
            raise ValueError(f"第 {i+1} 条采集记录无效，请重新核对所选尝试和校验值")
        seen.add(choice["id"])
        section = step["angle"], step["repeat"]
        signals[section + (step["band"],)][step["pol"], step["role"]] = points
        traces[section].append((i, step, choice))
    return signals, traces


def _deltas(results, comparison):
    """Bind UV data to exactly the active selection and preserve missing values."""
    if len(comparison) != len(results):
        raise ValueError("UV 对比点数与本次 VUV 结果不一致")
    for row, paired in zip(results, comparison):
        if (len(paired) != 11 or tuple(paired[:7]) != row or
                any(v is not None and not math.isfinite(v) for v in paired[7:])):
            raise ValueError("UV 对比数据与本次 VUV 结果不一致")
        deltas = tuple(None if a is None or b is None else a-b
                       for a, b in zip(row[4:], paired[7:10]))
        if paired[10] != deltas[2] or any(d is not None and not math.isfinite(d) for d in deltas):
            raise ValueError("VUV 与 UV 的反射率差值无效")
        yield (*paired[:10], *deltas)


def build_xlsx(run, series, dest: Path, *, comparison=None) -> Path:
    """Export verified Session.series() to a new workbook. Never replace an existing file."""
    import errno
    dest = Path(dest)
    if dest.exists():
        raise FileExistsError(str(dest))
    rows = reporting.results(run, series)
    signals, traces = _selected(run, series)
    paired = list(_deltas(rows, comparison)) if comparison is not None else None
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".xlsx-") as temporary:
        staging = Path(temporary) / "report.xlsx"
        with ZipFile(staging, "x", ZIP_DEFLATED, compresslevel=4) as archive:
            _write_package(archive, run, rows, signals, traces, paired)
        with staging.open("rb") as handle:
            os.fsync(handle.fileno())
        # Both operations atomically fail if another writer just took the name.
        if os.name == "nt":
            os.rename(staging, dest)
        else:
            try:
                os.link(staging, dest)
            except OSError as exc:
                if exc.errno in (errno.EPERM, errno.EOPNOTSUPP, errno.EXDEV, errno.ENOTSUP):
                    fd = os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666)
                    try:
                        with os.fdopen(fd, "wb") as out, staging.open("rb") as src:
                            out.write(src.read())
                            out.flush()
                            os.fsync(out.fileno())
                    except Exception:
                        try:
                            dest.unlink(missing_ok=True)
                        except OSError:
                            pass
                        raise
                else:
                    raise
    return dest
