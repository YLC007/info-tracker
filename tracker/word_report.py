"""Write one self-contained Word report for a completed collection run."""
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4
from zoneinfo import ZoneInfo

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Inches, Pt, RGBColor

TASKS = {'jobs': '招聘岗位', 'flights': '往返机票', 'all': '机票与招聘'}
COMPANIES = {'bilibili': '哔哩哔哩', 'huawei': '华为'}
EVENTS = {'first_seen': '首次发现', 'updated': '已更新', 'first_price': '首次报价',
          'available_again': '恢复报价', 'currency_changed': '币种变更', 'no_offer': '暂无报价'}


def source_name(name):
    prefix = name.split(':')[0]
    return COMPANIES.get(prefix, prefix) if prefix not in ('google-page', 'google-flights') else name


def linked(p, label, url):
    run = p.add_run(label)
    if url and url.startswith('https://'):
        run.font.color.rgb = RGBColor.from_string('205581')
        run.underline = True
        el = OxmlElement('w:hyperlink')
        el.set(qn('r:id'), p.part.relate_to(url, RT.HYPERLINK, is_external=True))
        el.append(run._r)
        p._p.append(el)


def table(doc, labels, widths, rows, numeric=()):
    t = doc.add_table(rows=1, cols=len(labels))
    t.autofit = False
    for col, width in zip(t.columns, widths):
        col.width = Inches(width)
    for n, fields in enumerate([labels, *rows]):
        row = t.rows[0] if n == 0 else t.add_row()
        row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
        if n == 0:
            row._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
        for idx, (cell, field) in enumerate(zip(row.cells, fields)):
            cell.width = Inches(widths[idx])
            para = cell.paragraphs[0]
            para.paragraph_format.space_after = Pt(3)
            para.paragraph_format.space_before = Pt(3)
            if idx in numeric:
                para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            if isinstance(field, tuple):
                linked(para, *field)
            else:
                para.add_run(str(field)).bold = n == 0
            if n == 0 or n % 2 == 0:
                shade = OxmlElement('w:shd')
                shade.set(qn('w:fill'), 'DFE6E9' if n == 0 else 'F4F6F6')
                cell._tc.get_or_add_tcPr().append(shade)


def change_text(event):
    if event is None:
        return '无变化'
    if event['event'] == 'price_changed':
        diff = Decimal(event['after']['total']) - Decimal(event['before']['total'])
        return f'{diff:+,f}'
    return EVENTS.get(event['event'], event['event'])


def write_report(root, task, results, *, demo=False):
    moment = datetime.now(ZoneInfo('Asia/Shanghai'))
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Inches(1)
    for name, size in [('Normal',12),('Title',19),('Heading 1',15)]:
        style = doc.styles[name]
        style.font.name, style.font.size = 'Times New Roman', Pt(size)
        style.font.color.rgb = RGBColor(0,0,0)
        fonts = style.element.get_or_add_rPr().rFonts
        for k in list(fonts.attrib):
            if 'theme' in k.lower():
                del fonts.attrib[k]
        fonts.set(qn('w:eastAsia'), 'Songti SC')
    for border in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr'):
        border.getparent().remove(border)
    pf = doc.styles['Normal'].paragraph_format
    pf.line_spacing, pf.space_after = 1.1, Pt(6)
    doc.core_properties.title = f'{TASKS[task]}采集报告'
    doc.add_paragraph(('演示数据　' if demo else '') + doc.core_properties.title, 'Title')
    doc.add_paragraph(moment.strftime('%Y 年 %m 月 %d 日 %H:%M:%S（北京时间）'))
    failures = [r for r in results if r.get('error')]
    changes = sum(len(r['changes']) for r in results)
    doc.add_paragraph(f'成功 {len(results)-len(failures)} 项，失败 {len(failures)} 项。本轮记录 {changes} 条变化（含首次收录）。')
    flights, jobs = ([r for r in results if r['kind']==k] for k in ('flights','jobs'))
    if flights:
        doc.add_heading('上海往返新加坡', level=1)
        fares = []
        for r in flights:
            events = {e['after']['id']:e for e in r['changes']}
            for f in r['items']:
                q = f.get('query', {})
                orig = q.get('origin') or q.get('departure_id','—')
                orig = {'PVG':'浦东','SHA':'虹桥','PVG,SHA':'浦东／虹桥'}.get(orig,orig)
                price = f"{f.get('currency','')} {Decimal(f['total']):,f}" if f.get('available') else '暂无报价'
                fares.append((q.get('departure_date') or q.get('outbound_date','—'),
                              q.get('return_date','—'), orig, (price,f.get('url')),change_text(events.get(f['id']))))
        if fares:
            doc.add_paragraph('报价为搜索时显示的往返起价。点击带下划线的价格可查看行程；涨跌与上次相同条件的报价比较。')
            table(doc,['出发日期','返程日期','机场','往返起价','较上次'],[1.25,1.25,1.0,1.65,1.35],fares,(3,4))
    if failures:
        doc.add_heading('未完成的查询',level=1)
        for r in failures:
            doc.add_paragraph(f"{source_name(r['name'])}　{r['error']}")
    if jobs:
        head = doc.add_heading('实习岗位',level=1)
        if flights and sum(len(r['items']) for r in jobs)>12:
            head.paragraph_format.page_break_before = True
        for r in jobs:
            if r.get('error'):
                continue
            items = r['items']
            company = source_name(r['name'])
            para = doc.add_paragraph(f'{company}　本轮匹配 {len(items)} 个岗位')
            if not items:
                para.add_run('，以招聘方的在招信息为准。')
                continue
            para.paragraph_format.keep_with_next = True
            events = {e['after']['id']:e for e in r['changes']}
            rows = [((j['title'],j.get('url')),j.get('location') or '未注明',change_text(events.get(j['id']))) for j in items]
            table(doc,['岗位（点击查看）','地点','较上次'],[3.9,1.4,1.2],rows)
    folder = root / 'reports'
    folder.mkdir(parents=True, exist_ok=True)
    name = moment.strftime('%Y%m%d-%H%M%S') + '-' + ('演示-' if demo else '') + TASKS[task] + '-' + uuid4().hex[:10] + '.docx'
    with NamedTemporaryFile(dir=folder,suffix='.tmp',delete=False) as f:
        tmp = Path(f.name)
    try:
        doc.save(tmp)
        tmp.replace(folder/name)
    finally:
        tmp.unlink(missing_ok=True)
    return folder / name
