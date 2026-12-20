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


MODELO = Path(__file__).with_name("face_landmarker.task")
JANELA = "Controle Facial | Q para sair"
REFERENCIAS = (1, 4, 5, 6, 19, 45, 275, 168, 195, 33, 133, 362, 263)


def preparar_quadro(quadro, largura_maxima, rgb=None):
    """Limita o custo de câmeras HD e reaproveita a memória para cores."""
    altura, largura = quadro.shape[:2]
    if 0 < largura_maxima < largura:
        tamanho = largura_maxima, round(altura * largura_maxima / largura)
        quadro = cv2.resize(quadro, tamanho, interpolation=cv2.INTER_LINEAR)
    cv2.flip(quadro, 1, dst=quadro)
    return quadro, cv2.cvtColor(quadro, cv2.COLOR_BGR2RGB, dst=rgb)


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
        self.base = None

    def medir(self, pontos):
        if not pontos:
            return None
        atuais = [(pontos[i].x, pontos[i].y) for i in REFERENCIAS]
        if not all(math.isfinite(v) for par in atuais for v in par):
            return None
        if self.base is None:
            self.base = atuais
        # Cada ponto vota pelo deslocamento a partir da própria referência.
        dx = median(x - a for (x, y), (a, b) in zip(atuais, self.base))
        dy = median(y - b for (x, y), (a, b) in zip(atuais, self.base))
        return SimpleNamespace(x=self.base[0][0] + dx, y=self.base[0][1] + dy)


class Cursor:
    def __init__(self, sensibilidade, suavizacao=0.24, zona=0.004, calibracao=2.5):
        self.ganho = sensibilidade
        self.suavizacao = suavizacao
        self.zona = zona
        self.calibracao = calibracao
        self.tela = pyautogui.size()
        self.ativo = True
        self.origem = None
        self.amostras = deque(maxlen=5)
        self.neutro = []
        self.tempo = None
        self.filtro = None

    def congelar(self):
        self.tempo = self.filtro = None
        self.amostras.clear()
        self.neutro.clear()

    def alternar(self):
        self.ativo = not self.ativo
        self.congelar()

    def atualizar(self, nariz, agora=None):
        if not self.ativo or nariz is None:
            self.congelar()
            return "PAUSADO" if not self.ativo else "SEM ROSTO"
        agora = time.monotonic() if agora is None else agora
        if self.tempo is None or agora - self.tempo > 0.35:
            self.congelar()
            self.inicio = self.tempo = agora
        dt = min(0.05, agora - self.tempo)
        self.tempo = agora
        self.amostras.append((nariz.x, nariz.y))
        medida = tuple(map(median, zip(*self.amostras)))
        if self.origem is None:
            self.neutro.append(medida)
            falta = self.calibracao - (agora - self.inicio)
            if falta > 0:
                return f"CALIBRANDO {falta:.1f}s"
            self.origem = tuple(map(median, zip(*self.neutro)))
            self.neutro.clear()
            self.inicio = agora
        if self.filtro is None:
            self.filtro = medida
            self.alvo = list(self.mapear(medida))
            self.seguindo = [False, False]
            self.inicio = agora
            return "ESTABILIZANDO"
        # Preserve a suavização em repouso e responda mais rápido a gestos amplos.
        erro = max(0, math.dist(medida, self.filtro) - self.zona)
        aceleracao = min(3, 1 + 80 * erro)
        peso = 1 - math.exp(-dt * aceleracao / self.suavizacao)
        self.filtro = tuple(a + peso * (b - a) for a, b in zip(self.filtro, medida))
        atual = pyautogui.position()
        for i, (x, meta) in enumerate(zip(self.mapear(self.filtro), self.mapear(medida))):
            # A zona morta inicia o movimento, mas não interrompe a aproximação final.
            margem = self.zona * self.ganho * self.tela[i]
            if self.seguindo[i] or abs(x - self.alvo[i]) > margem or x in (1, self.tela[i]-2):
                self.alvo[i] = x
                self.seguindo[i] = abs(x - meta) > 2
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

    def mapear(self, posicao):
        for x, centro, total in zip(posicao, self.origem, self.tela):
            u = (x - centro) * self.ganho
            # Curva menos sensível perto do centro, com saturação nas bordas.
            offset = u * (0.72 + 0.56 * abs(u))
            yield max(1, min(total - 2, round((0.5 + offset) * (total - 1))))


def abertura_boca(pontos, largura, altura):
    if not pontos:
        return None

    def distancia(i, j):
        return math.hypot((pontos[i].x - pontos[j].x) * largura,
                          (pontos[i].y - pontos[j].y) * altura)

    base = distancia(61, 291)
    return distancia(13, 14) / base if base >= 8 else None


class GestoBoca:
    def __init__(self, limite):
        self.limite = limite
        self.habilitado = True
        self.ultimo = None
        self.aviso_ate = 0
        self.cliques = 0
        self.reiniciar()

    def reiniciar(self):
        self.pronto = False
        self.inicio = None

    def alternar(self):
        self.habilitado = not self.habilitado
        self.reiniciar()

    def atualizar(self, valor, ativo, agora):
        if self.ultimo is not None and agora - self.ultimo > 0.25:
            self.reiniciar()
        self.ultimo = agora
        if not ativo or not self.habilitado or valor is None or not math.isfinite(valor):
            self.reiniciar()
        elif self.inicio is not None and agora > self.inicio + 1:
            self.reiniciar()
            return 2
        elif valor <= self.limite * 0.7:
            simples = self.inicio is not None and agora >= self.inicio + 0.25
            self.pronto, self.inicio = True, None
            return int(simples)
        elif self.pronto and self.inicio is None and valor >= self.limite:
            self.inicio = agora
        return 0


def controlar(cursor, gesto, nariz, valor, agora):
    ativo = cursor.ativo and nariz is not None and cursor.filtro is not None
    cliques = gesto.atualizar(valor, ativo and agora >= gesto.aviso_ate, agora)
    if not cliques and gesto.inicio is None:
        return cursor.atualizar(nariz, agora)
    cursor.tempo = agora
    if cliques:
        try:
            pyautogui.click(button="left", clicks=cliques, interval=0.04 if cliques == 2 else 0, _pause=False)
            gesto.cliques = cliques
            gesto.aviso_ate = agora + 1
        except pyautogui.FailSafeException:
            cursor.alternar()
            gesto.reiniciar()
            return "PAUSADO"
    return "APONTANDO"


def executar(indice, segundos, sensibilidade=5.0, limite_boca=0.30,
             suavizacao=0.24, zona=0.004, calibracao=2.5, largura_maxima=960):
    if not MODELO.is_file():
        raise FileNotFoundError(f"Modelo ausente em {MODELO}. Consulte o README.")
    opcoes = vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(MODELO)),
        running_mode=vision.RunningMode.VIDEO,
        num_faces=1,
    )
    with vision.FaceLandmarker.create_from_options(opcoes) as detector:
        camera = cv2.VideoCapture(indice)
        rastreador = Rastreador()
        try:
            if not camera.isOpened():
                raise RuntimeError(
                    f"Não foi possível abrir a câmera {indice}. Confira as permissões "
                    "do Windows, feche outros aplicativos ou tente --camera 1."
                )
            inicio = time.monotonic()
            anterior = -1
            quadros = maximo = 0
            cursor = Cursor(sensibilidade, suavizacao, zona, calibracao)
            gesto = GestoBoca(limite_boca)
            malha = False
            rgb = None
            while True:
                ok, quadro = camera.read()
                if not ok or quadro is None or not quadro.size:
                    raise RuntimeError("A câmera abriu, mas não enviou imagem. "
                                       "Confira a conexão e feche outros apps de vídeo.")
                quadro, rgb = preparar_quadro(quadro, largura_maxima, rgb)
                imagem = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                anterior = max(anterior + 1, int((time.monotonic() - inicio) * 1000))
                faces = detector.detect_for_video(imagem, anterior).face_landmarks
                pontos = faces[0] if faces else []
                altura, largura = quadro.shape[:2]
                if pontos:
                    desenhar(quadro, pontos, malha)
                nariz = rastreador.medir(pontos)
                if nariz is not None:
                    centro = (int(nariz.x * largura), int(nariz.y * altura))
                    cv2.circle(quadro, centro, 8, (0, 180, 255), 2, cv2.LINE_AA)
                valor = abertura_boca(pontos, largura, altura)
                agora = time.monotonic()
                status = controlar(cursor, gesto, nariz, valor, agora)
                modo = "LIGADO" if gesto.habilitado else "DESLIGADO"
                for ponto, cor, marca in [(cursor.origem, (255, 220, 0), cv2.MARKER_CROSS),
                                          (cursor.filtro, (0, 255, 255), cv2.MARKER_DIAMOND)]:
                    if ponto:
                        xy = (round(ponto[0]*largura), round(ponto[1]*altura))
                        cv2.drawMarker(quadro, xy, cor, marca, 24, 2)
                boca = "Sem medida" if valor is None else f"{valor:.2f}"
                if gesto.inicio is not None:
                    boca += f" | Aberta {agora - gesto.inicio:.2f}s"
                if agora < gesto.aviso_ate:
                    boca += " | CLIQUE DUPLO" if gesto.cliques == 2 else " | CLIQUE SIMPLES"
                elif modo == "LIGADO" and status in ("ATIVO", "MOVENDO") and not gesto.pronto:
                    boca += " | Feche a boca"
                quadros += 1
                maximo = max(maximo, len(pontos))
                estado = f"{len(pontos)} pontos" if pontos else "Nenhum rosto detectado"
                cv2.rectangle(quadro, (0, 0), (largura, 64), (30, 30, 30), -1)
                texto = f"{estado} | Cursor: {status} | P pausa | M malha | Q sai"
                for y, linha in [(25, texto), (52, f"C: Boca {modo} | {boca}")]:
                    escala = min(0.6, (largura - 20) / cv2.getTextSize(
                        linha, cv2.FONT_HERSHEY_SIMPLEX, 1, 1)[0][0])
                    cv2.putText(quadro, linha, (10, y), cv2.FONT_HERSHEY_SIMPLEX,
                                escala, (255, 255, 255), 1, cv2.LINE_AA)
                cv2.imshow(JANELA, quadro)
                tecla = cv2.waitKey(1) & 0xFF
                if tecla in (ord("m"), ord("M")):
                    malha = not malha
                if tecla in (ord("p"), ord("P")):
                    cursor.alternar()
                    gesto.reiniciar()
                if tecla in (ord("c"), ord("C")):
                    gesto.alternar()
                if tecla in (ord("q"), ord("Q"), 27):
                    break
                if cv2.getWindowProperty(JANELA, cv2.WND_PROP_VISIBLE) < 1:
                    break
                if segundos and time.monotonic() - inicio >= segundos:
                    break
            print(f"Quadros processados: {quadros}. Máximo de pontos por quadro: {maximo}.")
        finally:
            camera.release()
            cv2.destroyAllWindows()


def sessao_windows():
    """Mantenha o identificador aberto enquanto a câmera estiver em uso."""
    import ctypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel.CreateMutexW(None, False, r"Local\ControleFacial-Webcam")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        raise RuntimeError("O Controle Facial já está aberto.")
    return handle


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Controle do cursor pela webcam.")
    parser.add_argument("--camera", type=int, default=0, help="Índice da webcam")
    parser.add_argument("--largura-maxima", type=int, default=960, help="Largura em pixels (0 = original)")
    parser.add_argument("--segundos", type=float, default=0, help="Duração do teste (0 = livre)")
    parser.add_argument("--sensibilidade", type=float, default=5.0,
                        help="Ganho do movimento do nariz (padrão 5.0)")
    parser.add_argument("--limite-boca", type=float, default=0.30,
                        help="Abertura relativa da boca para clicar (padrão 0.30)")
    parser.add_argument("--suavizacao", type=float, default=0.24, help="Filtro em segundos")
    parser.add_argument("--zona", type=float, default=0.004, help="Zona morta em fração da imagem")
    parser.add_argument("--calibracao", type=float, default=2.5, help="Segundos em posição neutra")
    parser.add_argument("--teste", action="store_true", help="Valida o modelo sem abrir a câmera")
    args = parser.parse_args()
    if args.teste:
        import numpy as np
        opcoes = vision.FaceLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path=str(MODELO)))
        with vision.FaceLandmarker.create_from_options(opcoes) as detector:
            detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((240,320,3), np.uint8)))
        raise SystemExit(0)
    if args.largura_maxima != 0 and args.largura_maxima < 320:
        parser.error("Use 0 ou uma largura de pelo menos 320 pixels.")
    if not (0.02 <= args.suavizacao <= 2 and 0 <= args.zona <= 0.05 and 0.5 <= args.calibracao <= 15):
        parser.error("Use suavização de 0.02 a 2, zona de 0 a 0.05 e calibração de 0.5 a 15.")
    if not math.isfinite(args.sensibilidade) or args.sensibilidade <= 0:
        parser.error("Use uma sensibilidade positiva e finita.")
    if not math.isfinite(args.limite_boca) or args.limite_boca <= 0:
        parser.error("Use um limite de boca positivo e finito.")
    try:
        if sys.platform == "win32":
            sessao = sessao_windows()
        executar(args.camera, args.segundos, args.sensibilidade, args.limite_boca,
                 args.suavizacao, args.zona, args.calibracao, args.largura_maxima)
    except (OSError, RuntimeError, ValueError, cv2.error) as erro:
        if getattr(sys, "frozen", False) and sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, str(erro), "Controle Facial", 0x30)
        raise SystemExit(f"Erro: {erro}") from None
