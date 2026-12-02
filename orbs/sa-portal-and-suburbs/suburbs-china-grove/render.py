import sys, pypdfium2 as pdfium
pdf = pdfium.PdfDocument(sys.argv[1])
for i in range(len(pdf)):
    t = pdf[i].get_textpage().get_text_range()
    if 'Permits' in t and 'Permitting Officer' in t and 'Metric' not in t:
        print("page", i+1, repr(t[:200]))
        pdf[i].render(scale=2).to_pil().save(f"/tmp/cg_page{i+1}.png")
