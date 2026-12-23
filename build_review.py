"""Render all manuscript sections inside the existing HTML layout."""
from pathlib import Path
from markdown_it import MarkdownIt
from lxml import html, etree
import re, base64
p=Path(__file__).resolve().parent
src=p/'src'
md=MarkdownIt('commonmark',{'html':False}).enable('table')
def chapter(name):
    directory=src/'chapters' if name.startswith('ch') else src
    doc=html.fragment_fromstring(md.render((directory/f'{name}.md').read_text(encoding='utf-8')),create_parent='div')
    for t in doc.xpath('.//table'):
        before=t.getprevious()
        label=before.text_content()
        m=re.fullmatch(r'(표 (?:\d+|부록)-\d+\.)(.*)',label)
        assert m,label
        cap=etree.Element('caption'); span=etree.SubElement(cap,'span',{'class':'table-number'});span.text=m[1];span.tail=' '+m[2].strip()
        t.insert(0,cap); par=t.getparent();before.getparent().remove(before)
        # Measured narrow-screen overflow: keep the first column on one line.
        wide=m[1] in {'표 1-2.', '표 3-2.', '표 부록-3.'}
        attrs={'class':'table-wrap table-wide' if wide else 'table-wrap'}
        if wide: attrs.update({'tabindex':'0','aria-label':label})
        wrapper=etree.Element('div',attrs);par.replace(t,wrapper)
        if wide: etree.SubElement(wrapper,'div',{'class':'table-scroll-body'}).append(t)
        else: wrapper.append(t)
    for img in doc.xpath('.//img'):
        file=src/img.get('src'); alt=img.get('alt'); m=re.fullmatch(r'(그림 \d+-\d+\.)(.*)',alt);assert m,alt
        img.set('src','data:image/svg+xml;base64,'+base64.b64encode(file.read_bytes()).decode()); img.set('alt', etree.parse(str(file)).getroot().get('aria-label',alt))
        fig=etree.Element('figure',{'tabindex':'0','aria-label':m[1]+' '+m[2].strip()}); par=img.getparent();par.getparent().replace(par,fig);fig.append(img)
        cap=etree.SubElement(fig,'figcaption');span=etree.SubElement(cap,'span',{'class':'figure-number'});span.text=m[1];span.tail=' '+m[2].strip()
    for node in doc.xpath('.//p'):
        # citations in text-only portions, using original renderer conventions
        for el,attr in [(node,'text')]+[(c,'tail') for c in node]:
            value=getattr(el,attr)
            if not value or not re.search(r'\[\d+(?:, \d+)*\]',value):continue
            values=re.split(r'(\[\d+(?:, \d+)*\])',value)
            setattr(el,attr,values[0])
            at=0 if attr=='text' else node.index(el)+1
            tail_el=None
            for index,part in enumerate(values[1:],1):
                if index%2:
                    if tail_el is None:
                        setattr(el,attr,(getattr(el,attr) or '')+'[')
                    else:tail_el.tail=(tail_el.tail or '')+'['
                    for i,n in enumerate(part[1:-1].split(', ')):
                        if i:tail_el.tail=', '
                        a=etree.Element('a',href=f'#ref-{n}');a.text=n;node.insert(at,a);at+=1;tail_el=a
                    tail_el.tail=']'
                elif tail_el is not None:tail_el.tail=(tail_el.tail or '')+part
    if name=='references':
        for i, entry in enumerate(doc.xpath('./ol/li'),1):
            entry.set('id', f'ref-{i}')
    for i,h in enumerate(doc.xpath('.//h2'),1):h.set('id',f'{name}-s{i:02}')
    return f'<section id="{name}">'+''.join(html.tostring(el,encoding='unicode',method='html') for el in doc)+'</section>'
if __name__=='__main__':
    file=p/'draft/manuscript.html'; base=file.read_text(encoding='utf-8')
    sections=['author','prologue']+[f'ch{i:02}' for i in range(1,12)]+['epilogue','appendix','references']
    if '<section id="author">' not in base:
        anchor='<section id="prologue">'
        assert base.count(anchor)==1
        base=base.replace(anchor, '<section id="author"></section>'+anchor,1)
        nav='<a href="#prologue">'
        assert base.count(nav)==1
        base=base.replace('<li>'+nav, '<li><a href="#author">저자 소개 — 인정우</a></li><li>'+nav,1)
    for name in sections:
        pat=rf'<section id="{name}">.*?</section>'
        base,n=re.subn(pat,lambda m:chapter(name),base,flags=re.S);assert n==1
    base=base.replace('3장 설명 보완본 / 저자 검토용','저자 검토용').replace('루프 엔지니어링 — 검수 수정본','루프 엔지니어링 — 저자 검토용')
    # Approved subtitle and mobile-wide tables; desktop style is unchanged.
    base=base.replace('<p>에이전트가 목표를 달성하게 만드는 설계</p>',
                      '<p>AI 에이전트의 반복 실행과 통제·검증 실무 가이드</p>')
    # Fixed layout only for the three measured mobile exceptions.
    if '.table-wide .table-scroll-body{min-width:860px}' not in base:
        base=base.replace('.table-wrap{overflow-x:auto}',
                          '.table-wrap{overflow-x:auto}.table-wide .table-scroll-body{min-width:860px}')
    file.write_text(base,encoding='utf-8')
    print('Built all 16 manuscript sections.')
