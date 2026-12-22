"""Testes com entradas simuladas, sem câmera, áudio ou ações de teclado e mouse."""
import unittest
from types import SimpleNamespace as P
from unittest.mock import patch

import numpy as np

import rosto
import teclado


class Testes(unittest.TestCase):
    def setUp(self):
        sim = patch.object(rosto, "pyautogui")
        self.mouse = sim.start()
        self.addCleanup(sim.stop)
        self.mouse.size.return_value = (1920, 1080)
        self.mouse.position.return_value = (960, 540)
        self.mouse.moveTo.side_effect = self.mover
        self.cursor = rosto.Cursor(5)
        self.gesto = rosto.GestoBoca(.30)
        self.n = P(x=.5, y=.5)
        for i in range(100):
            self.cursor.atualizar(self.n, i / 30)

    def mover(self, x, y, **kw):
        self.assertLessEqual(rosto.math.dist((x,y), self.mouse.position()), 49)
        self.mouse.position.return_value = x,y

    def test_estabilidade(self):
        self.assertEqual(self.cursor.origem, (.5,.5))
        for i in range(100,400):
            self.n.x = .5 + .003 * (-1)**i
            self.n.y = .5 + .002 * rosto.math.sin(i/5)
            self.cursor.atualizar(self.n,i/30)
        self.mouse.moveTo.assert_not_called()

    def test_bordas_e_perda(self):
        self.n.x = self.n.y = .62
        for i in range(100,200):
            self.cursor.atualizar(self.n,i/30)
        self.assertEqual(self.mouse.position(), (1918,1078))
        self.mouse.moveTo.reset_mock()
        self.cursor.atualizar(None,7)
        self.n.x = self.n.y = .38
        self.cursor.atualizar(self.n,8)
        self.mouse.moveTo.assert_not_called()
        for i in range(1,100):
            self.cursor.atualizar(self.n,8+i/30)
        self.assertEqual(self.mouse.position(), (1,1))

    def passo(self,t,boca=0):
        return rosto.controlar(self.cursor,self.gesto,self.n,boca,t)

    def test_gesto(self):
        self.assertTrue(self.gesto.habilitado)
        self.passo(3.34)
        for i in range(11):
            self.passo(3.4+i*.1,.5)
        self.mouse.click.assert_not_called()
        for i in range(11,40):
            self.passo(3.4+i*.1,.5)
        self.passo(7.4)
        self.mouse.click.assert_called_once_with(button="left",clicks=2,interval=.04,_pause=False)

    def test_fechamento_apos_um_segundo(self):
        self.passo(3.34)
        for i in range(11):
            self.passo(3.4 + i * .1, .5)
        self.passo(4.43)
        self.mouse.click.assert_called_once_with(button="left", clicks=2, interval=.04, _pause=False)

    def test_perda_cancela_gesto(self):
        self.passo(3.34)
        for i in range(8):
            self.passo(3.4 + i * .1, .5)
        rosto.controlar(self.cursor, self.gesto, None, None, 4.2)
        for i in range(40):
            self.passo(4.3 + i * .1, .5)
        self.passo(8.3)
        self.mouse.click.assert_not_called()

    def test_limite_um_segundo(self):
        self.passo(3.34)
        for i in range(10):
            self.passo(3.4+i*.1,.5)
        self.mouse.click.assert_not_called()
        self.passo(4.4)
        self.mouse.click.assert_called_once_with(button="left",clicks=1,interval=0,_pause=False)

    def test_movimento(self):
        self.n.x = .7
        for i in range(6):
            self.passo(3.4+i*.04)
        antes = self.mouse.position()
        for i in range(12):
            self.passo(3.64+i*.04,.5)
        self.mouse.click.assert_not_called()
        self.passo(4.12)
        self.assertNotEqual(antes,self.mouse.position())
        self.mouse.click.assert_not_called()
        for i in range(30):
            self.passo(4.2+i*.04)
        parado=self.mouse.position()
        for i in range(12):
            self.passo(5.4+i*.04,.5)
        self.passo(5.9)
        self.assertEqual(parado,self.mouse.position())
        self.mouse.click.assert_called_once()

    def test_gesto_curto(self):
        self.passo(3.34)
        self.passo(3.4,.5)
        self.passo(3.5)
        self.mouse.click.assert_not_called()

    def test_abertura(self):
        pontos = [P(x=.5,y=.5) for _ in range(478)]
        pontos[61].x = .3
        pontos[14].y = .6
        self.assertAlmostEqual(rosto.abertura_boca(pontos,500,500),.5)

    def test_pausa(self):
        self.cursor.alternar()
        for i in range(20):
            self.passo(3.4+i*.1,.5)
        self.cursor.alternar()
        self.passo(5.5)
        self.mouse.moveTo.assert_not_called()
        self.mouse.click.assert_not_called()

    def test_referencias(self):
        r = rosto.Rastreador()
        pontos = [P(x=.4+i/2000,y=.5) for i in range(478)]
        base = r.medir(pontos)
        for p in pontos:
            p.x += .05
            p.y -= .03
        for i in rosto.REFERENCIAS[:6]:
            pontos[i].x += .2
            pontos[i].y += .1
        pos = r.medir(pontos)
        self.assertAlmostEqual(pos.x-base.x,.05)
        self.assertAlmostEqual(pos.y-base.y,-.03)
        self.assertIsNone(r.medir([]))

    def test_labios_independentes(self):
        r = rosto.Rastreador()
        pontos = [P(x=.5,y=.5) for _ in range(478)]
        base = r.medir(pontos)
        pontos[14].y += .1
        self.assertEqual(r.medir(pontos),base)

    def test_alvo_proximo(self):
        self.n.x = .51
        for i in range(100, 160):
            self.passo(i/30)
        self.assertLessEqual(abs(self.mouse.position()[0] - 1031), 3)

    def test_movimento_amplo(self):
        self.n.x = .55
        for i in range(100, 116):
            self.passo(i/30)
        self.assertGreaterEqual(self.mouse.position()[0], 960 + .90 * (1372 - 960))

    def test_video_hd(self):
        imagem = np.zeros((1080, 1920, 3), dtype=np.uint8)
        imagem[:, :960] = (15, 60, 95)
        quadro, rgb = rosto.preparar_quadro(imagem, 960)
        self.assertEqual(quadro.shape, (540, 960, 3))
        self.assertEqual(tuple(rgb[0, -1]), (95, 60, 15))
        self.assertEqual(tuple(rgb[0, 0]), (0, 0, 0))
        _, outro = rosto.preparar_quadro(imagem, 960, rgb)
        self.assertIs(rgb, outro)
        original, _ = rosto.preparar_quadro(imagem, 0)
        self.assertEqual(original.shape, (1080, 1920, 3))

    def test_sem_ampliar_video_pequeno(self):
        entrada = np.zeros((480, 640, 3), dtype=np.uint8)
        quadro, _ = rosto.preparar_quadro(entrada, 960)
        self.assertIs(quadro, entrada)

    def test_realocar_buffer_ao_mudar_resolucao(self):
        hd = np.zeros((1080, 1920, 3), dtype=np.uint8)
        sd = np.zeros((480, 640, 3), dtype=np.uint8)
        _, rgb_hd = rosto.preparar_quadro(hd, 960)
        _, rgb_sd = rosto.preparar_quadro(sd, 960, rgb_hd)
        self.assertEqual(rgb_sd.shape, (480, 640, 3))
        self.assertIsNot(rgb_hd, rgb_sd)

    def test_normalizacao_escala(self):
        r = rosto.Rastreador()
        pontos = [P(x=.5, y=.5, z=0.0) for _ in range(478)]
        pontos[33].x, pontos[263].x = .4, .6
        r.medir(pontos)
        # Usuário aproxima o rosto 1.5x (escala 0.2 -> 0.3) e desloca todos +0.03 em x.
        pontos_perto = [P(x=.53, y=.5, z=0.0) for _ in range(478)]
        pontos_perto[33].x, pontos_perto[263].x = .38, .68
        med = r.medir(pontos_perto)
        self.assertAlmostEqual(med.x - .5, .02, places=4)
        r.reiniciar()
        self.assertIsNone(r.base)

    def test_calibracao_rejeita_outliers(self):
        c = rosto.Cursor(5, calibracao=1.0)
        for i in range(30):
            x = .90 if i in (5, 18) else .50 + (0.0005 if i % 2 == 0 else -0.0005)
            c.atualizar(P(x=x, y=.50), i / 20)
        self.assertIsNotNone(c.origem)
        self.assertLess(abs(c.origem[0] - .50), 0.002)

    def test_ajuste_fino_sem_salto(self):
        self.n.x = .54
        for i in range(100, 140):
            self.passo(i / 30)
        antes = self.mouse.position()
        self.cursor.alternar_ajuste_fino()
        self.passo(140 / 30)
        depois = self.mouse.position()
        self.assertLessEqual(rosto.math.dist(antes, depois), 2)
        self.n.x = .55
        for i in range(141, 200):
            self.passo(i / 30)
        desloc_fino = self.mouse.position()[0] - antes[0]
        # Com ganho fino (0.40x), deslocar +0.01 move bem menos do que os ~76 px normais.
        self.assertGreater(desloc_fino, 15)
        self.assertLess(desloc_fino, 48)

    def test_recalibrar(self):
        self.cursor.alternar_ajuste_fino()
        self.cursor.recalibrar()
        self.assertIsNone(self.cursor.origem)
        self.assertFalse(self.cursor.ajuste_fino)
        status = self.cursor.atualizar(P(x=.6, y=.4), 10.0)
        self.assertTrue(status.startswith("CALIBRANDO"))

    def test_abertura_3d_compensa_yaw_e_rejeita_giro_extremo(self):
        # Rosto girado ~37 graus (cos=0.8, sin=0.6): largura 2D cai, 3D preserva 0.20.
        pontos = [P(x=.5, y=.5, z=0.0) for _ in range(478)]
        pontos[61].x, pontos[61].z = .42, -.06
        pontos[291].x, pontos[291].z = .58, .06
        pontos[13].y, pontos[14].y = .48, .52
        self.assertAlmostEqual(rosto.abertura_boca(pontos, 500, 500), .20, places=3)
        # Giro extremo (~60 graus): base_2d / base_3d < 0.65 deve retornar None.
        pontos[61].x, pontos[61].z = .45, -.0866
        pontos[291].x, pontos[291].z = .55, .0866
        self.assertIsNone(rosto.abertura_boca(pontos, 500, 500))

    def test_precisao_diagonal_e_alvo_proximo_rapido(self):
        for i in range(100, 190):
            t = (i - 100) / 89
            self.n.x = .5 + .04 * t
            self.n.y = .5 + .04 * t
            self.passo(i / 30)
        x, y = self.mouse.position()
        erro_diag = abs((x - 960) / 1919 - (y - 540) / 1079) * 1919
        self.assertLessEqual(erro_diag, 4.0)

    def test_validacao_args(self):
        import contextlib
        import io
        parser = rosto.criar_parser()
        for ruins in (["--camera", "-1"], ["--segundos", "-2"], ["--segundos", "nan"], ["--beta", "-1"]):
            args = parser.parse_args(ruins)
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                rosto.validar_args(parser, args)

    def test_tolerancia_falha_camera(self):
        import contextlib
        import io
        quadro = np.zeros((240, 320, 3), dtype=np.uint8)
        leituras = [(False, None)] * 5 + [(True, quadro)]
        cam = P(
            isOpened=lambda: True,
            read=lambda: leituras.pop(0) if leituras else (False, None),
            release=lambda: None,
        )
        res = P(face_landmarks=[])
        det = P(detect_for_video=lambda img, ts: res)
        with (
            patch.object(rosto.Path, "is_file", return_value=True),
            patch.object(rosto, "abrir_camera", return_value=cam),
            patch.object(rosto, "Painel", **{"return_value.ate":0,"return_value.quadro.return_value":None}),
            patch.object(rosto.vision.FaceLandmarker, "create_from_options",
                         return_value=contextlib.nullcontext(det)),
            patch.object(rosto.cv2, "imshow"),
            patch.object(rosto.cv2, "waitKey", return_value=ord("q")),
            patch.object(rosto.cv2, "getWindowProperty", return_value=1),
            patch.object(rosto.cv2, "destroyAllWindows"),
            patch.object(rosto.time, "sleep"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            rosto.executar(0, 0)
        self.assertEqual(len(leituras), 0)

    def test_estabilidade_com_picos_e_alvo_pequeno_ruidoso(self):
        import random
        rng = random.Random(7)
        self.n.x, self.n.y = .51, .50
        for i in range(100, 160):
            pico = .012 if i == 115 else 0.0
            self.n.x = .51 + rng.gauss(0, .0008) + pico
            self.n.y = .50 + rng.gauss(0, .0008)
            self.passo(i / 30)
        self.assertLessEqual(abs(self.mouse.position()[0] - 1031), 3)
        self.assertLessEqual(abs(self.mouse.position()[1] - 540), 3)

    def test_elemento_editavel(self):
        self.assertTrue(teclado.elemento_editavel({"control_type": 50004, "is_enabled": True, "value_readonly": False}))
        self.assertFalse(teclado.elemento_editavel({"control_type": 50004, "is_enabled": True, "is_password": True}))
        self.assertFalse(teclado.elemento_editavel({"control_type": 50004, "is_enabled": True, "value_readonly": True}))
        self.assertFalse(teclado.elemento_editavel({"control_type": 50004, "is_enabled": False}))
        self.assertFalse(teclado.elemento_editavel({"control_type": 50030, "is_enabled": True, "value_readonly": True, "is_value_avail": True}))
        self.assertTrue(teclado.elemento_editavel({"control_type": 50030, "is_enabled": True, "is_text_edit_avail": True, "value_readonly": False}))
        self.assertFalse(teclado.elemento_editavel({"control_type": 50003, "is_enabled": True, "value_readonly": True}))
        self.assertTrue(teclado.elemento_editavel({"control_type": 50003, "is_enabled": True, "value_readonly": False, "is_text_edit_avail": True}))
        self.assertFalse(teclado.elemento_editavel({"control_type": 50000, "is_enabled": True, "tem_caret": False}))
        self.assertTrue(teclado.elemento_editavel({"control_type": 50000, "is_enabled": True, "tem_caret": True}))
        # Chromium contenteditable: Document com value_readonly=True mas text_readonly=False.
        self.assertTrue(teclado.elemento_editavel({"control_type": 50030, "is_enabled": True, "value_readonly": True, "text_readonly": False}))
        self.assertFalse(teclado.elemento_editavel({"control_type": 50030, "is_enabled": True, "value_readonly": False, "text_readonly": True}))
        self.assertTrue(teclado.elemento_editavel({"control_type": 50026, "aria_role": "textbox", "is_enabled": True, "value_readonly": False}))
        self.assertFalse(teclado.elemento_editavel({"janela_ignorada": True, "control_type": 50004, "is_enabled": True}))

    def test_callback_ao_clicar(self):
        eventos = []
        self.passo(3.34)
        for t in (3.4, 3.5, 3.6, 3.7):
            rosto.controlar(self.cursor, self.gesto, self.n, 0.5, t, ao_clicar=lambda: eventos.append("clique"))
        self.assertEqual(eventos, [])
        rosto.controlar(self.cursor, self.gesto, self.n, 0.0, 3.8, ao_clicar=lambda: eventos.append("clique"))
        self.assertEqual(eventos, ["clique"])

    def test_teclado_virtual_agendamento_e_alternar(self):
        abertos = []
        info_atual = {"control_type": 50004, "is_enabled": True, "value_readonly": False}
        tv = teclado.TecladoVirtual(
            modo="osk",
            atraso=0.0,
            intervalo=1.0,
            inspecionar=lambda: info_atual,
            abrir=lambda modo: abertos.append(modo),
            em_teclado=lambda: False,
        )
        self.assertTrue(tv.agendar_verificacao())
        for _ in range(50):
            if abertos:
                break
            rosto.time.sleep(0.01)
        self.assertEqual(abertos, ["osk"])
        # Cooldown evita reabertura imediata.
        tv._verificar_e_abrir()
        self.assertEqual(abertos, ["osk"])
        # Desativar impede novos disparos.
        tv.alternar()
        self.assertFalse(tv.agendar_verificacao())
        # Campo não editável não abre o teclado.
        tv.alternar()
        tv._ultimo_disparo = -1e9
        info_atual = {"control_type": 50000, "is_enabled": True, "tem_caret": False}
        tv._verificar_e_abrir()
        self.assertEqual(abertos, ["osk"])

    def test_teclado_modo_desligado_e_parser(self):
        tv = teclado.TecladoVirtual(modo="desligado", em_teclado=lambda: False)
        self.assertFalse(tv.ativo)
        self.assertFalse(tv.agendar_verificacao())
        parser = rosto.criar_parser()
        self.assertEqual(parser.parse_args(["--teclado", "tabtip"]).teclado, "tabtip")
        self.assertEqual(parser.parse_args(["--teclado", "desligado"]).teclado, "desligado")
        import contextlib
        import io
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parser.parse_args(["--teclado", "invalido"])

    def test_modelo_teclado_grade_acoes(self):
        enviados = []
        m = teclado.ModeloTeclado()
        self.assertEqual((m.linha, m.coluna), (2, 5))
        self.assertEqual(m.codigo_em(m.linha, m.coluna), "h")
        self.assertFalse(m.ativar(lambda a, v: enviados.append((a, v))))
        self.assertEqual(enviados[-1], ("texto", "h"))
        # Move até MAI (SHIFT), ativa maiúsculas e verifica 'Ç'
        m.definir_posicao(3, 0)
        self.assertFalse(m.ativar(lambda a, v: enviados.append((a, v))))
        self.assertTrue(m.maiusculas)
        m.definir_posicao(2, 9)
        m.ativar(lambda a, v: enviados.append((a, v)))
        self.assertEqual(enviados[-1], ("texto", "Ç"))
        # Camada de acentos
        m.definir_posicao(4, 0)
        m.ativar(lambda a, v: enviados.append((a, v)))
        m.definir_posicao(1, 0)
        m.ativar(lambda a, v: enviados.append((a, v)))
        self.assertEqual(enviados[-1], ("texto", "Á"))
        # Volta para ABC e seleciona X (fechar)
        m.definir_posicao(4, 0)
        m.ativar(lambda a, v: enviados.append((a, v)))
        self.assertEqual(m.camada, 0)
        m.definir_posicao(0, 10)
        self.assertTrue(m.ativar(lambda a, v: enviados.append((a, v))))
        # Wrap-around horizontal e vertical
        m.definir_posicao(0, 0)
        self.assertEqual(m.mover(0, -1), (0, 10))
        self.assertEqual(m.mover(-1, 0), (4, 10))

    def _rodar_trajetoria(self, nav, segs, ganho=5.0, t0=1.0):
        t = t0
        dt = 1 / 30
        eventos = []
        a0 = segs[0][0][0]
        for _ in range(5):
            nav.atualizar(P(x=a0[0], y=a0[1]), (0.5, 0.5), ganho, t)
            t += dt
        for (a, b), dur in segs:
            n = max(1, round(dur / dt))
            for i in range(1, n + 1):
                f = i / n
                r = nav.atualizar(
                    P(x=a[0] + (b[0] - a[0]) * f, y=a[1] + (b[1] - a[1]) * f),
                    (0.5, 0.5), ganho, t,
                )
                if r != (0, 0):
                    eventos.append(r)
                t += dt
        return eventos

    def test_navegador_direcional_histerese_e_repeticao(self):
        nav = teclado.NavegadorDirecional(atraso_centro=0.0)
        # Virar para direita -> voltar para frente -> virar direita de novo: NÃO volta sozinho!
        ev1 = self._rodar_trajetoria(nav, [
            (((.50, .50), (.55, .50)), .25),
            (((.55, .50), (.55, .50)), .15),
            (((.55, .50), (.50, .50)), .25),
            (((.50, .50), (.50, .50)), .30),
            (((.50, .50), (.55, .50)), .25),
        ])
        self.assertEqual(ev1, [(0, 1), (0, 1)])
        # Esperar 1.5s e voltar devagar ou rápido para frente também NÃO desfaz!
        nav.reiniciar()
        ev2 = self._rodar_trajetoria(nav, [
            (((.50, .50), (.55, .50)), .25),
            (((.55, .50), (.55, .50)), 1.50),
            (((.55, .50), (.50, .50)), .60),
        ])
        self.assertEqual(ev2, [(0, 1)])
        # Virar direita -> voltar para frente -> virar esquerda além da frente funciona!
        nav.reiniciar()
        ev3 = self._rodar_trajetoria(nav, [
            (((.50, .50), (.55, .50)), .25),
            (((.55, .50), (.50, .50)), .25),
            (((.50, .50), (.50, .50)), .30),
            (((.50, .50), (.45, .50)), .25),
        ])
        self.assertEqual(ev3, [(0, 1), (0, -1)])
        # Continuar virando mais para direita sem voltar para frente anda várias teclas!
        nav.reiniciar()
        ev4 = self._rodar_trajetoria(nav, [
            (((.50, .50), (.54, .50)), .25),
            (((.54, .50), (.54, .50)), .25),
            (((.54, .50), (.58, .50)), .25),
            (((.58, .50), (.58, .50)), .25),
            (((.58, .50), (.62, .50)), .25),
        ])
        self.assertEqual(ev4, [(0, 1), (0, 1), (0, 1)])
        # Cima/baixo voltando para frente não desfazem
        nav.reiniciar()
        ev_u = self._rodar_trajetoria(nav, [
            (((.50, .50), (.50, .46)), .25),
            (((.50, .46), (.50, .46)), .20),
            (((.50, .46), (.50, .50)), .25),
        ])
        self.assertEqual(ev_u, [(-1, 0)])
        nav.reiniciar()
        ev_d = self._rodar_trajetoria(nav, [
            (((.50, .50), (.50, .54)), .25),
            (((.50, .54), (.50, .54)), .20),
            (((.50, .54), (.50, .50)), .25),
        ])
        self.assertEqual(ev_d, [(1, 0)])
        # Jitter de repouso com picos não move nada
        import random
        rng = random.Random(1)
        nav.reiniciar()
        ev_j = []
        for i in range(300):
            sp = .008 if i % 47 == 0 else 0.0
            r = nav.atualizar(P(x=.5 + rng.gauss(0, .002) + sp, y=.5 + rng.gauss(0, .002)), (.5, .5), 5.0, 1.0 + i / 30)
            if r != (0, 0):
                ev_j.append(r)
        self.assertEqual(ev_j, [])

    def test_navegador_reancora_centro_ao_olhar_para_teclado(self):
        nav = teclado.NavegadorDirecional(atraso_centro=0.25)
        origem_tela = (0.5, 0.5)
        # Usuário olha para baixo (y=0.56) onde o teclado está: NÃO deve disparar baixo!
        for i in range(15):
            self.assertEqual(nav.atualizar(P(x=0.5, y=0.56), origem_tela, 5.0, 1.0 + i * 0.03), (0, 0))
        self.assertIsNotNone(nav.centro)
        self.assertAlmostEqual(nav.centro[1], 0.56, places=3)
        # Movimento direto para direita (0.5 -> 0.55 em 0.25s) e volta para frente não desfaz!
        ev = []
        t = 1.5
        for (a, b), dur in [(((.50, .56), (.55, .56)), .25), (((.55, .56), (.50, .56)), .25)]:
            n = round(dur * 30)
            for i in range(1, n + 1):
                f = i / n
                r = nav.atualizar(P(x=a[0] + (b[0] - a[0]) * f, y=a[1] + (b[1] - a[1]) * f), origem_tela, 5.0, t)
                if r != (0, 0):
                    ev.append(r)
                t += 1 / 30
        self.assertEqual(ev, [(0, 1)])

    def test_modo_teclado_no_controlar_ate_fechar_x(self):
        enviados = []
        tv = teclado.TecladoVirtual(
            modo="grade",
            atraso=0.0,
            enviar=lambda a, v: enviados.append((a, v)),
            criar_janela=None,
            em_teclado=lambda: False,
        )
        tv.navegador.atraso_centro = 0.0
        self.assertTrue(tv.abrir_grade())
        self.assertTrue(tv.em_modo_teclado())
        self.mouse.moveTo.reset_mock()
        self.mouse.click.reset_mock()
        # Primeiros quadros ancoram olhando para frente (0.5, 0.5)
        t = 3.30
        for _ in range(5):
            rosto.controlar(self.cursor, self.gesto, self.n, 0.0, t, teclado_auto=tv)
            t += 1 / 30
        # Virada direta para direita (0.50 -> 0.55 em 0.25s): 'h' -> 'j'
        for i in range(1, 9):
            self.n.x = 0.50 + 0.05 * (i / 8)
            st = rosto.controlar(self.cursor, self.gesto, self.n, 0.0, t, teclado_auto=tv)
            t += 1 / 30
        self.assertEqual(st, "TECLADO")
        self.assertEqual(tv.modelo.codigo_em(tv.modelo.linha, tv.modelo.coluna), "j")
        self.mouse.moveTo.assert_not_called()
        # Olhar de volta para frente (0.55 -> 0.50) NÃO pode voltar para 'h'!
        for i in range(1, 9):
            self.n.x = 0.55 - 0.05 * (i / 8)
            rosto.controlar(self.cursor, self.gesto, self.n, 0.0, t, teclado_auto=tv)
            t += 1 / 30
        self.assertEqual(tv.modelo.codigo_em(tv.modelo.linha, tv.modelo.coluna), "j")
        # Seleciona 'j' abrindo a boca
        for dt in (0.05, 0.15, 0.25, 0.35):
            rosto.controlar(self.cursor, self.gesto, self.n, 0.5, t + dt, teclado_auto=tv)
        rosto.controlar(self.cursor, self.gesto, self.n, 0.0, t + 0.45, teclado_auto=tv)
        self.assertEqual(enviados, [("texto", "j")])
        self.mouse.click.assert_not_called()
        # Selecionar X fecha teclado e volta para o cursor
        tv.modelo.definir_posicao(0, 10)
        t2 = t + 1.0
        for dt in (0.0, 0.1, 0.2, 0.3, 0.4):
            rosto.controlar(self.cursor, self.gesto, self.n, 0.0, t2 + dt, teclado_auto=tv)
        for dt in (0.5, 0.6, 0.7, 0.8):
            rosto.controlar(self.cursor, self.gesto, self.n, 0.5, t2 + dt, teclado_auto=tv)
        st_final = rosto.controlar(self.cursor, self.gesto, self.n, 0.0, t2 + 0.9, teclado_auto=tv)
        self.assertFalse(tv.em_modo_teclado())
        self.assertEqual(st_final, "ESTABILIZANDO")

    def test_ctypes_nao_conflita_com_pyautogui_position(self):
        import pyautogui
        import sys
        if sys.platform == "win32":
            teclado.clique_em_teclado()
            pos = pyautogui.position()
            self.assertEqual(len(pos), 2)


    def test_pausa_olhos(self):
        from painel import Pausa
        p=Pausa()
        eventos=[]
        for i in range(81):
            abertos=i in (0,41)
            if p.medir((.3,.3) if abertos else (.1,.1), i/10,.16,2):
                eventos.append(i)
        self.assertEqual(eventos,[21,62])

    def test_camera_fechada(self):
        import contextlib
        from unittest.mock import MagicMock
        cam=MagicMock()
        cam.isOpened.return_value=False
        with patch.object(rosto,"abrir_camera",return_value=cam), patch.object(
                rosto.vision.FaceLandmarker,"create_from_options",return_value=contextlib.nullcontext(None)), patch.object(rosto.cv2,"destroyAllWindows"):
            with self.assertRaisesRegex(RuntimeError,"abrir a câmera"):
                rosto.executar(0,0)
            cam.release.assert_called_once()

    def test_troca_de_campo(self):
        info=dict(destino=(12,34,(5,)),is_password=False,control_type=50004)
        enviados=[]
        tv=teclado.TecladoVirtual(atraso=0,inspecionar=lambda:info,criar_janela=None,
                                  enviar=lambda *a:enviados.append(a))
        tv._verificar_e_abrir()
        self.assertTrue(tv.em_modo_teclado())
        info["destino"]=(12,34,(6,))
        tv.selecionar_atual()
        self.assertFalse(enviados)
        self.assertFalse(tv.em_modo_teclado())

    def test_sugestao_enter(self):
        m=teclado.ModeloTeclado()
        log=[]
        def tecla(l,c):
            m.definir_posicao(l,c)
            m.ativar(lambda *a:log.append(a))
        m.prefixo="obri"
        tecla(0,0)
        self.assertEqual(log,[("texto","gado ")])
        tecla(2,10)
        self.assertEqual(len(log),1)
        tecla(2,10)
        self.assertEqual(len(log),2)

    def test_duplo_confirmado(self):
        self.gesto.confirmar=True
        self.passo(3.34)
        for i in range(15):
            self.passo(3.4+i*.1,.5)
        self.mouse.click.assert_not_called()
        self.passo(5)
        self.assertEqual(self.mouse.click.call_args.kwargs["clicks"],2)

    def test_arraste_e_perda(self):
        import painel
        from unittest.mock import MagicMock
        with patch.object(painel,"pyautogui",self.mouse),patch.object(painel.tk,"Tk"),patch.object(painel.Painel,"tela"),patch.object(painel.Painel,"carregar"):
            ui=painel.Painel(self.cursor,self.gesto,0)
            ui.modo="Arrastar"
            for i in range(8):
                rosto.controlar(self.cursor,self.gesto,self.n,.5 if 0<i<7 else 0,3.34+i*.1,painel=ui)
            self.mouse.mouseDown.assert_called_once()
            ui.cfg={"olho":.16,"pausa":2}
            ui.quadro(5,[],640,480,None,None,MagicMock())
            self.mouse.mouseUp.assert_called_once()


    def test_perfil_e_calibracao(self):
        import painel
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as pasta, patch.object(painel,"ARQUIVO",Path(pasta)/"config.json"), patch.object(painel.tk,"Tk"), patch.object(painel.Painel,"tela"):
            ui=painel.Painel(self.cursor,self.gesto,0)
            ui.cfg["ganho"]=7
            ui.fase=0
            ui.amp=[]
            ui.medidas=[]
            ui.inicio=0
            for i,(x,y) in enumerate(((.57,.5),(.46,.5),(.5,.45),(.5,.56),(.5,.5))):
                ui.t=3*(i+1)
                ui.calibrar(P(x=x,y=y),.4)
            novo=painel.Painel(rosto.Cursor(5),rosto.GestoBoca(.3),0)
            self.assertAlmostEqual(novo.c.amplitude[0],.07)
            self.assertAlmostEqual(novo.c.amplitude[1],.04)
            self.assertEqual(novo.c.ganho,7)

    def test_direito_rolagem(self):
        import painel
        from unittest.mock import MagicMock
        with patch.object(painel,"pyautogui",self.mouse),patch.object(painel.tk,"Tk"),patch.object(painel.Painel,"tela"),patch.object(painel.Painel,"carregar"):
            ui=painel.Painel(self.cursor,self.gesto,0)
            ui.modo="Direito"
            for i in range(8):
                rosto.controlar(self.cursor,self.gesto,self.n,.5 if 0<i<7 else 0,3.34+i*.1,painel=ui)
            self.mouse.click.assert_called_once_with(button="right",_pause=False)
            self.assertEqual(ui.modo,"")
            ui.cfg={"olho":.16,"pausa":2}
            ui.modo="Rolar"
            tv=MagicMock()
            tv.em_modo_teclado.return_value=False
            ui.quadro(6,[],640,480,P(x=.5,y=.6),0,tv)
            self.mouse.scroll.assert_called_once_with(-2,_pause=False)

    def test_irregular(self):
        for i,v in enumerate((0,.4,.55,.32,.51,.33,.31,0)):
            self.passo(3.4+i*.1,v)
        self.mouse.click.assert_not_called()


if __name__ == "__main__":
    unittest.main()
