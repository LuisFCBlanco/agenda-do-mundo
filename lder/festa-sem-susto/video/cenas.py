import sys, weasyprint, json, subprocess, os
W,H=1080,1920
CENAS=json.load(open(sys.argv[1]))["cenas"]
SVG='''<svg width="300" height="300" viewBox="0 0 120 120" fill="none" stroke="#F2A541" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M14 104h92"/><path d="M22 104V58l38-30 38 30v46"/><path d="M34 104c0-14 8-22 20-22 6 0 10 2 13 6 3-3 7-4 11-4 8 0 12 6 12 14v6"/><path d="M50 82c-3-6-2-12 2-14 3 6 3 10 1 14"/><circle cx="62" cy="92" r="1.6" fill="#F2A541"/><path d="M70 98c4 2 8 2 12 0"/><path d="M98 20l3 6 6 1-6 2-3 6-2-6-6-2 6-1z"/><path d="M12 30l2 4 4 1-4 1-2 4-1-4-4-1 4-1z"/></svg>'''
for i,c in enumerate(CENAS,1):
    pill = '<span style="background:#F2A541;color:#1D2B4F;font-weight:600;font-size:40px;padding:20px 40px;border-radius:999px">E-book + checklist · R$ 19,90</span>' if c.get("preco") else ''
    corpo = f'<p style="margin:36px 0 0 0;font-size:{c.get("ctam",60)}px;line-height:1.3;font-weight:{c.get("cpeso",500)};color:{c.get("cor","#D9DEEA")}">{c["corpo"]}</p>' if c.get("corpo") else ''
    icone = f'<div style="text-align:center">{SVG}</div>' if c.get("icone") else '<div></div>'
    html=f'''<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Nunito:wght@700;800;900&family=Inter:wght@500;600&display=swap">
<style>@page{{size:{W}px {H}px;margin:0}}body{{margin:0}}</style></head><body>
<div style="width:{W}px;height:{H}px;box-sizing:border-box;background:#1D2B4F;padding:270px 90px 360px 90px;display:flex;flex-direction:column;justify-content:space-between;font-family:Inter,sans-serif;color:#FFFFFF">
<div style="display:flex;justify-content:space-between;align-items:center"><span style="font-family:Nunito;font-weight:900;font-size:56px">Festa sem Susto</span><span style="font-size:32px;font-weight:600;letter-spacing:0.08em;text-transform:uppercase;color:#F2A541">Réveillon</span></div>
<div><h1 style="margin:0;font-family:Nunito;font-size:{c.get("tam",104)}px;line-height:1.05;font-weight:900">{c["titulo"]}</h1>{corpo}</div>
{icone}
<div style="text-align:center;min-height:90px">{pill}</div>
</div></body></html>'''
    weasyprint.HTML(string=html).write_pdf(f"c{i}.pdf")
    subprocess.run(["pdftoppm","-r","96","-png","-singlefile",f"c{i}.pdf",f"cena-{i:02d}"],check=True)
    os.remove(f"c{i}.pdf")
