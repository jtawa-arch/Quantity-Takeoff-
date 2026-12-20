"""Plantas de teste do levantamento automático: PDF e DXF com legenda, símbolos e etiquetas."""
import io

import ezdxf
import fitz

LARGURA, ALTURA = 1190, 842
NOMES = {'detector': 'DETECTOR DE FUMAÇA ÓPTICO', 'acionador': 'ACIONADOR MANUAL TIPO QUEBRE O VIDRO',
         'avisador': 'AVISADOR SONORO E VISUAL', 'central': 'CENTRAL DE ALARME DE INCÊNDIO'}


def simbolo(page, tipo, x, y):
    """Desenho de cada equipamento, com 14 pontos de lado (a central é maior)."""
    vermelho = dict(color=(.8, 0, 0), width=.6)
    if tipo == 'detector':
        page.draw_circle((x, y), 7, **vermelho)
        page.draw_polyline([(x-3, y+3.5), (x+3, y+3.5), (x-3, y-3.5), (x+3, y-3.5)], **vermelho)
    elif tipo == 'acionador':
        page.draw_rect((x-7, y-7, x+7, y+7), **vermelho)
        page.draw_line((x-7, y-7), (x+7, y+7), **vermelho)
        page.draw_circle((x+3, y-3), 2, **vermelho)
    elif tipo == 'avisador':
        page.draw_polyline([(x-7, y+6), (x+7, y+6), (x, y-7), (x-7, y+6)], **vermelho)
        page.draw_line((x, y-7), (x, y+6), **vermelho)
        page.draw_line((x-3.5, y), (x+3.5, y), **vermelho)
    elif tipo == 'referencia':                 # Detector de fumaça das Referências do sistema: meio círculo cheio.
        page.draw_circle((x, y), 9, **vermelho)
        forma = page.new_shape()
        forma.draw_sector((x, y), (x, y-9), -180)
        forma.finish(color=(.8, 0, 0), fill=(.8, 0, 0), width=.6)
        forma.commit()
    elif tipo == 'caixa':                      # Peça de outro desenho, encostada embaixo de um símbolo.
        page.draw_rect((x-7, y-7, x+7, y+7), **vermelho)
        page.draw_circle((x, y), 2, **vermelho)
    elif tipo == 'ponto':                      # O mesmo acionador desenhado diferente da legenda: círculo com ponto cheio.
        page.draw_circle((x, y), 6, color=(.8, 0, 0), width=1.2)
        forma = page.new_shape()
        forma.draw_circle((x, y), 2)
        forma.finish(color=(.8, 0, 0), fill=(.8, 0, 0), width=.6)
        forma.commit()
    elif tipo == 'pilar':                      # Arquitetura: pilar cinza, dois quadrados com os cantos ligados.
        cinza = dict(color=(.45, .45, .45), width=.5)
        page.draw_rect((x-8, y-8, x+8, y+8), **cinza)
        page.draw_rect((x-6, y-6, x+6, y+6), **cinza)
        for sx in (-1, 1):
            for sy in (-1, 1):
                page.draw_line((x+8*sx, y+8*sy), (x+6*sx, y+6*sy), **cinza)
    elif tipo == 'central':
        page.draw_rect((x-11, y-7, x+11, y+7), **vermelho)
        for dx in (-5, 0, 5):
            page.draw_line((x+dx, y-7), (x+dx, y+2), **vermelho)
        page.draw_line((x-11, y+2), (x+11, y+2), **vermelho)


def planta(pontos, legenda=('detector', 'acionador', 'avisador', 'central'), extras=(), escala='1:75'):
    """Uma prancha em PDF. ``pontos``: [(tipo, x, y[, etiqueta])]; ``extras``: [(texto, x, y)]."""
    with fitz.open() as doc:
        page = doc.new_page(width=LARGURA, height=ALTURA)
        page.draw_rect((15, 15, LARGURA-15, ALTURA-15), width=1)
        for x in range(80, 901, 205):          # Paredes: linhas compridas da arquitetura.
            page.draw_line((x, 60), (x, 780), width=.4)
        page.draw_line((80, 420), (900, 420), width=.4)
        for tipo, x, y, *etiqueta in pontos:
            simbolo(page, tipo, x, y)
            if etiqueta:
                page.insert_text((x+10, y+3), etiqueta[0], fontsize=6)
        if legenda:
            page.insert_text((950, 100), 'LEGENDA', fontsize=10)
            for n, tipo in enumerate(legenda):
                simbolo(page, tipo, 965, 130+30*n)
                page.insert_text((990, 133+30*n), NOMES[tipo], fontsize=7)
            page.insert_text((950, 760), 'ESCALA '+escala, fontsize=7)
        for texto, x, y in extras:
            page.insert_text((x, y), texto, fontsize=7)
        return doc.tobytes()


def desenho(pontos, blocos, legenda=(), layers=('SDAI',)):
    """Um DXF com blocos inseridos. ``blocos``: {nome: forma}; ``pontos``: [(nome, x, y[, etiqueta])]."""
    doc = ezdxf.new('R2010')
    doc.units = 4
    for layer in layers:
        doc.layers.add(layer)
    for nome, forma in blocos.items():
        bloco = doc.blocks.new(nome)
        if forma == 'circulo':
            bloco.add_circle((0, 0), 3)
            bloco.add_line((-3, 0), (3, 0))
        elif forma == 'quadrado':
            bloco.add_lwpolyline([(-3, -3), (3, -3), (3, 3), (-3, 3)], close=True)
        else:
            bloco.add_lwpolyline([(-3, -3), (3, -3), (0, 3)], close=True)
    espaco = doc.modelspace()
    for nome, x, y, *etiqueta in pontos:
        espaco.add_blockref(nome, (x, y), dxfattribs={'layer': 'SDAI'})
        if etiqueta:
            espaco.add_text(etiqueta[0], height=2.5).set_placement((x+4, y-1))
    for nome, texto, x, y in legenda:
        espaco.add_blockref(nome, (x, y), dxfattribs={'layer': 'SDAI'})
        espaco.add_text(texto, height=2.5).set_placement((x+8, y-1))
    saida = io.StringIO()
    doc.write(saida)
    return saida.getvalue().encode('utf-8')
