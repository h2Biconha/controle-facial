import argparse
import math
import sys
import time
from collections import deque
from pathlib import Path
from statistics import median
from types import SimpleNamespace

import cv2
import mediapipe as mp
import pyautogui
from mediapipe.tasks.python import vision

import teclado
from painel import Painel


MODELO = Path(__file__).with_name("face_landmarker.task")
JANELA = "Controle Facial | Q para sair"
REFERENCIAS = (1, 4, 5, 6, 19, 45, 275, 168, 195, 33, 133, 362, 263)


def preparar_quadro(quadro, largura_maxima, rgb=None):
    """Limita o custo de câmeras HD com reamostragem nítida e reuso de buffer."""
    altura, largura = quadro.shape[:2]
    if 0 < largura_maxima < largura:
        tamanho = largura_maxima, round(altura * largura_maxima / largura)
        quadro = cv2.resize(quadro, tamanho, interpolation=cv2.INTER_AREA)
    cv2.flip(quadro, 1, dst=quadro)
    if rgb is not None and rgb.shape != quadro.shape:
        rgb = None
    return quadro, cv2.cvtColor(quadro, cv2.COLOR_BGR2RGB, dst=rgb)


def _tem_z(ponto):
    z = getattr(ponto, "z", None)
    return isinstance(z, (int, float)) and math.isfinite(z)


def _distancia_pontos(a, b, largura, altura, usar_z=True):
    dx = (a.x - b.x) * largura
    dy = (a.y - b.y) * altura
    if usar_z and _tem_z(a) and _tem_z(b):
        dz = (a.z - b.z) * largura
        return math.sqrt(dx * dx + dy * dy + dz * dz)
    return math.hypot(dx, dy)


def _alpha_corte(dt, frequencia):
    tau = 1.0 / (2.0 * math.pi * frequencia)
    return 1.0 / (1.0 + tau / dt)


def _calcular_origem(amostras):
    """Média aparada por MAD para rejeitar piscadas e desvios na calibração."""
    mx, my = (median(vals) for vals in zip(*amostras))
    distancias = [math.hypot(x - mx, y - my) for x, y in amostras]
    mad = median(distancias)
    limite = max(0.002, 2.5 * mad)
    inliers = [ponto for ponto, dist in zip(amostras, distancias) if dist <= limite]
    if len(inliers) < max(1, len(amostras) // 2):
        return (mx, my), mad
    n = len(inliers)
    cx = sum(x for x, _ in inliers) / n
    cy = sum(y for _, y in inliers) / n
    rms = math.sqrt(sum((x - cx) ** 2 + (y - cy) ** 2 for x, y in inliers) / n)
    return (cx, cy), rms


def desenhar(quadro, pontos, malha=False):
    altura, largura = quadro.shape[:2]
    if malha:
        for ponto in pontos:
            xy = int(ponto.x * largura), int(ponto.y * altura)
            cv2.circle(quadro, xy, 1, (80, 255, 120), -1, cv2.LINE_AA)
    for i in REFERENCIAS:
        xy = int(pontos[i].x * largura), int(pontos[i].y * altura)
        cv2.circle(quadro, xy, 3, (0, 140, 255), -1, cv2.LINE_AA)


class Rastreador:
    def __init__(self):
        self.reiniciar()

    def reiniciar(self):
        self.base = None
        self.escala_base = None

    def medir(self, pontos):
        if not pontos:
            return None
        atuais = [(pontos[i].x, pontos[i].y) for i in REFERENCIAS]
        if not all(math.isfinite(v) for par in atuais for v in par):
            return None
        escala = _distancia_pontos(pontos[33], pontos[263], 1.0, 1.0)
        if not math.isfinite(escala):
            escala = 0.0
        if self.base is None:
            self.base = atuais
            self.escala_base = escala
        # Cada ponto vota pelo deslocamento a partir da própria referência.
        dx = median(x - a for (x, y), (a, b) in zip(atuais, self.base))
        dy = median(y - b for (x, y), (a, b) in zip(atuais, self.base))
        # Normaliza pela distância interocular para manter o ganho ao aproximar/afastar.
        if self.escala_base >= 0.02 and escala >= 0.02:
            fator = max(0.65, min(1.6, self.escala_base / escala))
            dx *= fator
            dy *= fator
        return SimpleNamespace(x=self.base[0][0] + dx, y=self.base[0][1] + dy)


class Cursor:
    def __init__(self, sensibilidade, suavizacao=0.24, zona=0.004, calibracao=2.5, beta=28.0):
        self.amplitude = None
        self.ganho = sensibilidade
        self.suavizacao = suavizacao
        self.zona = zona
        self.calibracao = calibracao
        self.beta = beta
        self.d_corte = 1.0
        self.fator_fino = 0.40
        self.tela = pyautogui.size()
        self.ativo = True
        self.ajuste_fino = False
        self.ancora_fino = None
        self.origem = None
        self.estabilidade = None
        self.amostras = deque(maxlen=5)
        self.neutro = []
        self.tempo = None
        self.filtro = None
        self.d_filtro = (0.0, 0.0)
        self.alvo = None
        self.seguindo = False

    def congelar(self):
        self.tempo = self.filtro = None
        self.d_filtro = (0.0, 0.0)
        self.ancora_fino = None
        self.seguindo = False
        self.amostras.clear()
        self.neutro.clear()

    def recalibrar(self):
        self.origem = None
        self.estabilidade = None
        self.ajuste_fino = False
        self.tela = pyautogui.size()
        self.congelar()

    def alternar(self):
        self.ativo = not self.ativo
        self.congelar()

    def alternar_ajuste_fino(self):
        self.ajuste_fino = not self.ajuste_fino
        self.ancora_fino = self.filtro if (self.ajuste_fino and self.filtro is not None) else None
        self.seguindo = False

    def atualizar(self, nariz, agora=None):
        if not self.ativo or nariz is None:
            self.congelar()
            return "PAUSADO" if not self.ativo else "SEM ROSTO"
        agora = time.monotonic() if agora is None else agora
        if self.tempo is None or agora - self.tempo > 0.35:
            self.congelar()
            self.inicio = self.tempo = agora
        dt = min(0.05, max(0.0, agora - self.tempo))
        self.tempo = agora
        self.amostras.append((nariz.x, nariz.y))
        medida = tuple(map(median, zip(*self.amostras)))
        if self.origem is None:
            self.neutro.append(medida)
            falta = self.calibracao - (agora - self.inicio)
            if falta > 0:
                return f"CALIBRANDO {falta:.1f}s"
            self.origem, self.estabilidade = _calcular_origem(self.neutro)
            self.neutro.clear()
            self.inicio = agora
        if self.filtro is None:
            self.filtro = medida
            self.d_filtro = (0.0, 0.0)
            if self.ajuste_fino and self.ancora_fino is None:
                self.ancora_fino = medida
            self.alvo = list(self.mapear_float(medida))
            self.seguindo = False
            self.inicio = agora
            return "ESTABILIZANDO"
        # Filtro 1€: ultraestável em repouso e rápido em deslocamentos amplos.
        if dt > 0:
            alfa_d = _alpha_corte(dt, self.d_corte)
            dx_bruto = (medida[0] - self.filtro[0]) / dt
            dy_bruto = (medida[1] - self.filtro[1]) / dt
            self.d_filtro = (
                self.d_filtro[0] + alfa_d * (dx_bruto - self.d_filtro[0]),
                self.d_filtro[1] + alfa_d * (dy_bruto - self.d_filtro[1]),
            )
            min_fc = 0.55 / (2.0 * math.pi * self.suavizacao)
            v_zona = max(0.004, self.zona * 5.0)
            vel_ef = max(0.0, math.hypot(*self.d_filtro) - v_zona)
            peso = _alpha_corte(dt, min_fc + self.beta * vel_ef)
            self.filtro = tuple(a + peso * (b - a) for a, b in zip(self.filtro, medida))
        if self.ajuste_fino and self.ancora_fino is None:
            self.ancora_fino = self.filtro
        atual = pyautogui.position()
        fxy = tuple(self.mapear_float(self.filtro))
        mxy = tuple(self.mapear_float(medida))
        escala_ganho = self.ganho * (self.fator_fino if self.ajuste_fino else 1.0)
        margens = [max(1e-6, self.zona * escala_ganho * total) for total in self.tela]
        borda = any(x <= 1.5 or x >= total - 2.5 for x, total in zip(fxy, self.tela))
        # Zona morta radial (elíptica na proporção da tela) para mira diagonal fluida.
        if self.seguindo or math.hypot(
            (fxy[0] - self.alvo[0]) / margens[0],
            (fxy[1] - self.alvo[1]) / margens[1],
        ) > 1.0 or borda:
            self.alvo = list(fxy)
            self.seguindo = math.hypot(fxy[0] - mxy[0], fxy[1] - mxy[1]) > 1.0
        delta = [a - b for a, b in zip(self.alvo, atual)]
        distancia = math.hypot(*delta)
        rampa = min(1, (agora - self.inicio) / 0.55)
        passo = min(0.025, dt * 0.72) * self.tela[0] * rampa
        if distancia >= 0.5:
            fator = min(1, passo / distancia, max(1 / distancia, 1 - math.exp(-dt / 0.065)))
            destino = [round(p + d * fator) for p, d in zip(atual, delta)]
            if tuple(destino) != tuple(atual):
                try:
                    pyautogui.moveTo(*destino, _pause=False)
                except pyautogui.FailSafeException:
                    self.alternar()
                    return "PAUSADO"
        return "ATIVO" if rampa == 1 and distancia < 6 else "MOVENDO"

    def mapear_float(self, posicao):
        ancora = self.ancora_fino if (self.ajuste_fino and self.ancora_fino is not None) else None
        for i, (x, centro, total) in enumerate(zip(posicao, self.origem, self.tela)):
            if ancora is not None:
                u = ((ancora[i] - centro) + (x - ancora[i]) * self.fator_fino) * self.ganho
            else:
                u = (x - centro) * self.ganho
            if self.amplitude:
                u *= .1 / self.amplitude[(0 if u >= 0 else 1) if i == 0 else (3 if u >= 0 else 2)]
            # Curva menos sensível perto do centro, com saturação nas bordas.
            offset = u * (0.72 + 0.56 * abs(u))
            yield max(1.0, min(total - 2.0, (0.5 + offset) * (total - 1)))

    def mapear(self, posicao):
        for valor in self.mapear_float(posicao):
            yield round(valor)


def abertura_boca(pontos, largura, altura, yaw_minimo=0.65):
    if not pontos:
        return None
    p61, p291, p13, p14 = pontos[61], pontos[291], pontos[13], pontos[14]
    usar_z = all(_tem_z(p) for p in (p61, p291, p13, p14))
    base_2d = _distancia_pontos(p61, p291, largura, altura, usar_z=False)
    if base_2d < 8:
        return None
    base_3d = _distancia_pontos(p61, p291, largura, altura, usar_z=usar_z)
    if base_3d <= 0:
        return None
    # Em giros laterais fortes, evita cliques acidentais por distorção de perspectiva.
    if usar_z and (base_2d / base_3d) < yaw_minimo:
        return None
    return _distancia_pontos(p13, p14, largura, altura, usar_z=usar_z) / base_3d


class GestoBoca:
    def __init__(self, limite):
        self.curto, self.duplo, self.confirmar = .25, 1., False
        self.limite = limite
        self.habilitado = True
        self.ultimo = None
        self.aviso_ate = 0
        self.cliques = 0
        self.reiniciar()

    def reiniciar(self):
        self.pronto = False
        self.inicio = None
        self.anterior = None
        self.inversoes = self.sentido = 0

    def alternar(self):
        self.habilitado = not self.habilitado
        self.reiniciar()

    def atualizar(self, valor, ativo, agora):
        if self.ultimo is not None and agora - self.ultimo > 0.25:
            self.reiniciar()
        self.ultimo = agora
        if not ativo or not self.habilitado or valor is None or not math.isfinite(valor):
            self.reiniciar()
        elif self.inicio is not None and valor > self.limite*.7 and self.irregular(valor):
            self.reiniciar()
        elif self.inicio is not None and agora > self.inicio + self.duplo and (not self.confirmar or valor <= self.limite*.7):
            self.reiniciar()
            return 2
        elif valor <= self.limite * 0.7:
            simples = self.inicio is not None and agora >= self.inicio + self.curto
            self.reiniciar()
            self.pronto = True
            return int(simples)
        elif self.pronto and self.inicio is None and valor >= self.limite:
            self.inicio = agora
            self.anterior = valor
        return 0

    def irregular(self, valor):
        delta = valor-self.anterior
        if abs(delta) > self.limite*.22:
            sentido = 1 if delta>0 else -1
            if self.sentido and sentido != self.sentido:
                self.inversoes += 1
            self.anterior, self.sentido = valor, sentido
        return self.inversoes >= 3


def controlar(cursor, gesto, nariz, valor, agora, ao_clicar=None, teclado_auto=None, painel=None):
    if teclado_auto is not None and teclado_auto.em_modo_teclado():
        ativo = cursor.ativo and nariz is not None and cursor.origem is not None
        cliques = gesto.atualizar(valor, ativo and agora >= gesto.aviso_ate, agora)
        if cliques:
            fechou = teclado_auto.selecionar_atual()
            gesto.cliques = 1
            gesto.aviso_ate = agora + (0.8 if fechou else 0.5)
            if fechou:
                cursor.congelar()
                gesto.reiniciar()
                return "ESTABILIZANDO"
            return "TECLADO"
        if gesto.inicio is not None:
            cursor.tempo = agora
            teclado_auto.navegar_limpar(recalibrar=False)
            return "SELECIONANDO"
        if not cursor.ativo:
            teclado_auto.navegar_limpar(recalibrar=False)
            return "PAUSADO"
        if nariz is None:
            teclado_auto.navegar_limpar(recalibrar=False)
            return "SEM ROSTO"
        if cursor.origem is None:
            teclado_auto.navegar_limpar(recalibrar=True)
            return cursor.atualizar(nariz, agora)
        cursor.tempo = agora
        teclado_auto.atualizar_navegacao(nariz, cursor.origem, cursor.ganho, agora)
        return "TECLADO"
    ativo = cursor.ativo and nariz is not None and cursor.filtro is not None
    if ativo and gesto.inicio is None and cursor.alvo and not (painel and painel.arrastando):
        if math.dist(cursor.alvo, pyautogui.position()) > cursor.tela[0]*.075:
            ativo = False
    cliques = gesto.atualizar(valor, ativo and agora >= gesto.aviso_ate, agora)
    if not cliques and gesto.inicio is None:
        return cursor.atualizar(nariz, agora)
    cursor.tempo = agora
    if cliques:
        try:
            if painel and painel.modo:
                gesto.aviso_ate = agora + .75
                gesto.cliques = 1
                if painel.modo == "Direito":
                    painel.soltar()
                    pyautogui.click(button="right", _pause=False)
                    return "DIREITO"
                if painel.arrastando:
                    painel.soltar()
                    return "SOLTO"
                painel.arrastando = True
                pyautogui.mouseDown(_pause=False)
                return "ARRASTANDO"
            pyautogui.click(button="left", clicks=cliques, interval=0.04 if cliques == 2 else 0, _pause=False)
            gesto.cliques = cliques
            gesto.aviso_ate = agora + 1
            if ao_clicar is not None:
                ao_clicar()
        except pyautogui.FailSafeException:
            cursor.alternar()
            gesto.reiniciar()
            return "PAUSADO"
    return "APONTANDO"


def abrir_camera(indice):
    camera = cv2.VideoCapture(indice)
    if camera.isOpened():
        return camera
    camera.release()
    if sys.platform == "win32" and hasattr(cv2, "CAP_DSHOW"):
        return cv2.VideoCapture(indice, cv2.CAP_DSHOW)
    return cv2.VideoCapture(indice)


def desenhar_barra_boca(quadro, valor, limite, x0, y0, barra_l=140, barra_a=12):
    escala_max = max(limite * 1.6, 0.5)
    cv2.rectangle(quadro, (x0, y0), (x0 + barra_l, y0 + barra_a), (70, 70, 70), -1)
    if valor is not None and math.isfinite(valor):
        preench = max(0, min(barra_l, round(barra_l * valor / escala_max)))
        cor = (0, 200, 255) if valor >= limite else (80, 220, 120)
        if preench > 0:
            cv2.rectangle(quadro, (x0, y0), (x0 + preench, y0 + barra_a), cor, -1)
    for fracao, cor in ((limite * 0.7, (190, 190, 190)), (limite, (0, 140, 255))):
        tx = x0 + max(0, min(barra_l, round(barra_l * fracao / escala_max)))
        cv2.line(quadro, (tx, y0 - 2), (tx, y0 + barra_a + 2), cor, 2)


def executar(indice, segundos, sensibilidade=5.0, limite_boca=0.30,
             suavizacao=0.24, zona=0.004, calibracao=2.5, largura_maxima=960,
             beta=28.0, modo_teclado="grade"):
    if not MODELO.is_file():
        raise FileNotFoundError(f"Modelo ausente em {MODELO}. Consulte o README.")
    opcoes = vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(MODELO)),
        running_mode=vision.RunningMode.VIDEO,
        num_faces=1,
        min_face_detection_confidence=0.6,
        min_face_presence_confidence=0.6,
        min_tracking_confidence=0.6,
    )
    with vision.FaceLandmarker.create_from_options(opcoes) as detector:
        camera = abrir_camera(indice)
        rastreador = Rastreador()
        teclado_auto = painel = None
        try:
            if not camera.isOpened():
                raise RuntimeError(
                    f"Não foi possível abrir a câmera {indice}. Confira as permissões "
                    "do Windows, feche outros aplicativos ou tente --camera 1."
                )
            inicio = ultimo_quadro = ultima_tela = time.monotonic()
            anterior = -1
            quadros = maximo = falhas = 0
            fps = 0.0
            cursor = Cursor(sensibilidade, suavizacao, zona, calibracao, beta=beta)
            gesto = GestoBoca(limite_boca)
            teclado_auto = teclado.TecladoVirtual(modo=modo_teclado)
            painel = Painel(cursor, gesto, inicio)
            malha = False
            rgb = None
            while True:
                ok, quadro = camera.read()
                if not ok or quadro is None or not quadro.size:
                    falhas += 1
                    painel.soltar()
                    painel.alvo = None
                    painel.pausa.inicio = None
                    cursor.congelar()
                    teclado_auto.fechar()
                    if falhas % 15 == 0:
                        camera.release()
                        if falhas >= 60:
                            raise RuntimeError("A câmera parou de enviar imagem. Verifique a conexão.")
                        camera = (cv2.VideoCapture(indice, cv2.CAP_DSHOW) if sys.platform == 'win32' and falhas in (15,45) else abrir_camera(indice))
                        cursor.recalibrar()
                        rastreador.reiniciar()
                    time.sleep(0.04)
                    continue
                falhas = 0
                quadro, rgb = preparar_quadro(quadro, largura_maxima, rgb)
                imagem = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                agora_ts = time.monotonic()
                dt_fps = agora_ts - ultimo_quadro
                ultimo_quadro = agora_ts
                if dt_fps > 0:
                    fps_inst = 1.0 / dt_fps
                    fps = fps_inst if fps == 0 else fps * 0.85 + fps_inst * 0.15
                anterior = max(anterior + 1, int((agora_ts - inicio) * 1000))
                faces = detector.detect_for_video(imagem, anterior).face_landmarks
                pontos = faces[0] if faces else []
                altura, largura = quadro.shape[:2]
                if pontos:
                    desenhar(quadro, pontos, malha)
                nariz = rastreador.medir(pontos)
                if nariz is None and cursor.origem is None:
                    rastreador.reiniciar()
                if nariz is not None:
                    centro = (int(nariz.x * largura), int(nariz.y * altura))
                    cv2.circle(quadro, centro, 8, (0, 180, 255), 2, cv2.LINE_AA)
                valor = abertura_boca(pontos, largura, altura)
                agora = time.monotonic()
                if agora - ultima_tela >= 1.0:
                    cursor.tela = pyautogui.size()
                    ultima_tela = agora
                try:
                    status = painel.quadro(agora, pontos, largura, altura, nariz, valor, teclado_auto)
                    if status is None:
                        status = controlar(cursor, gesto, nariz, valor, agora,
                                           ao_clicar=teclado_auto.agendar_verificacao,
                                           teclado_auto=teclado_auto, painel=painel)
                    if not cursor.ativo:
                        painel.soltar()
                except pyautogui.FailSafeException:
                    painel.soltar()
                    cursor.ativo = False
                    cursor.congelar()
                    status = "PAUSADO"
                if painel.arrastando:
                    status = "ARRASTANDO"
                elif painel.modo and status in ("ATIVO","MOVENDO"):
                    status = painel.modo.upper()
                if agora < painel.ate and cursor.ativo:
                    status += " " + painel.aviso
                modo = "ON" if gesto.habilitado else "OFF"
                modo_tec = "ON" if teclado_auto.ativo else "OFF"
                if cursor.origem is not None:
                    raio_zona = max(2, round(cursor.zona * largura))
                    ox, oy = round(cursor.origem[0] * largura), round(cursor.origem[1] * altura)
                    cv2.circle(quadro, (ox, oy), raio_zona, (180, 180, 80), 1, cv2.LINE_AA)
                cor_filtro = (80, 255, 120) if cursor.ajuste_fino else (0, 255, 255)
                for ponto, cor, marca in [(cursor.origem, (255, 220, 0), cv2.MARKER_CROSS),
                                          (cursor.filtro, cor_filtro, cv2.MARKER_DIAMOND)]:
                    if ponto:
                        xy = (round(ponto[0] * largura), round(ponto[1] * altura))
                        cv2.drawMarker(quadro, xy, cor, marca, 24, 2)
                boca = "Sem medida" if valor is None else f"{valor:.2f}"
                if gesto.inicio is not None:
                    fracao = min(1., (agora - gesto.inicio) / gesto.duplo)
                    cv2.ellipse(quadro, (largura-32, 105), (21,21), -90, 0, fracao*360,
                                (0,200,255), 5, cv2.LINE_AA)
                    boca += f" | Aberta {agora - gesto.inicio:.2f}s"
                if agora < gesto.aviso_ate:
                    if status == "TECLADO":
                        boca += " | SELECIONADO"
                    else:
                        boca += " | CLIQUE DUPLO" if gesto.cliques == 2 else " | CLIQUE SIMPLES"
                elif modo == "ON" and status in ("ATIVO", "MOVENDO", "TECLADO") and not gesto.pronto:
                    boca += " | Feche a boca"
                quadros += 1
                maximo = max(maximo, len(pontos))
                estado = f"{len(pontos)} pts" if pontos else "Sem rosto"
                tag_fino = " FINO" if cursor.ajuste_fino else ""
                cv2.rectangle(quadro, (0, 0), (largura, 72), (30, 30, 30), -1)
                texto = (f"{estado} | {status}{tag_fino} | {fps:.0f} fps | "
                         "P pausa | F fino | R recalib | Q sai")
                linha2 = f"C Boca {modo} | K Teclado {modo_tec} | {boca} | M malha"
                barra_l = 140 if largura >= 520 else 0
                larg_l2 = largura - 20 - (barra_l + 16 if barra_l else 0)
                for y, linha, max_w in [(26, texto, largura - 20), (54, linha2, max(120, larg_l2))]:
                    tam = cv2.getTextSize(linha, cv2.FONT_HERSHEY_SIMPLEX, 1, 1)[0][0]
                    escala = min(0.58, max_w / max(1, tam))
                    cv2.putText(quadro, linha, (10, y), cv2.FONT_HERSHEY_SIMPLEX,
                                escala, (255, 255, 255), 1, cv2.LINE_AA)
                if barra_l:
                    desenhar_barra_boca(quadro, valor, limite_boca, largura - barra_l - 12, 44, barra_l)
                cv2.imshow(JANELA, quadro)
                tecla = cv2.waitKey(1) & 0xFF
                if tecla in (ord("m"), ord("M")):
                    malha = not malha
                if tecla in (ord("p"), ord("P")):
                    painel.soltar()
                    cursor.alternar()
                    gesto.reiniciar()
                if tecla in (ord("c"), ord("C")):
                    painel.soltar()
                    gesto.alternar()
                if tecla in (ord("k"), ord("K")):
                    teclado_auto.alternar()
                if tecla in (ord("f"), ord("F")):
                    cursor.alternar_ajuste_fino()
                if tecla in (ord("r"), ord("R")):
                    rastreador.reiniciar()
                    painel.soltar()
                    cursor.recalibrar()
                    gesto.reiniciar()
                    teclado_auto.navegar_limpar(recalibrar=True)
                if tecla in (ord("q"), ord("Q"), 27):
                    break
                if cv2.getWindowProperty(JANELA, cv2.WND_PROP_VISIBLE) < 1:
                    break
                if segundos and time.monotonic() - inicio >= segundos:
                    break
            print(f"Quadros processados: {quadros}. Máximo de pontos por quadro: {maximo}.")
        finally:
            if painel:
                painel.soltar()
                painel.ui.destroy()
            if teclado_auto:
                teclado_auto.fechar()
            camera.release()
            cv2.destroyAllWindows()


def _mensagem_windows(texto, icone=0x30):
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, str(texto), "Controle Facial", icone)


class ParserGUI(argparse.ArgumentParser):
    """Exibe ajuda e erros via caixa de diálogo no executável sem console."""

    def _frozen_win(self):
        return getattr(sys, "frozen", False) and sys.platform == "win32"

    def print_help(self, file=None):
        if self._frozen_win() and file is None:
            _mensagem_windows(self.format_help(), icone=0x40)
            return
        super().print_help(file)

    def error(self, message):
        if self._frozen_win():
            _mensagem_windows(f"{message}\n\n{self.format_usage()}", icone=0x30)
            self.exit(2)
        super().error(message)


def sessao_windows():
    """Mantenha o identificador aberto enquanto a câmera estiver em uso."""
    import ctypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel.CloseHandle.restype = ctypes.c_bool
    handle = kernel.CreateMutexW(None, False, r"Local\ControleFacial-Webcam")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel.CloseHandle(handle)
        raise RuntimeError("O Controle Facial já está aberto.")
    return handle


def validar_args(parser, args):
    if args.camera < 0:
        parser.error("Use um índice de câmera maior ou igual a 0.")
    if not math.isfinite(args.segundos) or args.segundos < 0:
        parser.error("Use --segundos maior ou igual a 0 e finito.")
    if args.largura_maxima != 0 and args.largura_maxima < 320:
        parser.error("Use 0 ou uma largura de pelo menos 320 pixels.")
    if not (0.02 <= args.suavizacao <= 2 and 0 <= args.zona <= 0.05 and 0.5 <= args.calibracao <= 15):
        parser.error("Use suavização de 0.02 a 2, zona de 0 a 0.05 e calibração de 0.5 a 15.")
    if not math.isfinite(args.beta) or args.beta < 0:
        parser.error("Use um valor de --beta maior ou igual a 0 e finito.")
    if not math.isfinite(args.sensibilidade) or args.sensibilidade <= 0:
        parser.error("Use uma sensibilidade positiva e finita.")
    if not math.isfinite(args.limite_boca) or args.limite_boca <= 0:
        parser.error("Use um limite de boca positivo e finito.")


def criar_parser():
    parser = ParserGUI(description="Controle do cursor pela webcam.")
    parser.add_argument("--camera", type=int, default=0, help="Índice da webcam")
    parser.add_argument("--largura-maxima", type=int, default=960, help="Largura em pixels (0 = original)")
    parser.add_argument("--segundos", type=float, default=0, help="Duração do teste (0 = livre)")
    parser.add_argument("--sensibilidade", type=float, default=5.0,
                        help="Ganho do movimento do nariz (padrão 5.0)")
    parser.add_argument("--limite-boca", type=float, default=0.30,
                        help="Abertura relativa da boca para clicar (padrão 0.30)")
    parser.add_argument("--suavizacao", type=float, default=0.24, help="Filtro em segundos")
    parser.add_argument("--beta", type=float, default=28.0,
                        help="Aceleração adaptativa do filtro 1€ (padrão 28.0)")
    parser.add_argument("--zona", type=float, default=0.004, help="Zona morta em fração da imagem")
    parser.add_argument("--calibracao", type=float, default=2.5, help="Segundos em posição neutra")
    parser.add_argument("--teclado", choices=teclado.MODOS_TECLADO, default="grade",
                        help="Teclado virtual ao clicar em campos editáveis (padrão grade)")
    parser.add_argument("--teste", action="store_true", help="Valida o modelo sem abrir a câmera")
    return parser


if __name__ == "__main__":
    parser = criar_parser()
    args = parser.parse_args()
    if args.teste:
        import numpy as np
        import tkinter as tk
        interface = tk.Tk()
        interface.withdraw()
        interface.destroy()
        opcoes = vision.FaceLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path=str(MODELO)))
        with vision.FaceLandmarker.create_from_options(opcoes) as detector:
            detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((240,320,3), np.uint8)))
        raise SystemExit(0)
    validar_args(parser, args)
    try:
        if sys.platform == "win32":
            sessao = sessao_windows()
        executar(args.camera, args.segundos, args.sensibilidade, args.limite_boca,
                 args.suavizacao, args.zona, args.calibracao, args.largura_maxima,
                 args.beta, args.teclado)
    except (OSError, RuntimeError, ValueError, cv2.error) as erro:
        if getattr(sys, "frozen", False) and sys.platform == "win32":
            _mensagem_windows(erro, icone=0x30)
        raise SystemExit(f"Erro: {erro}") from None
