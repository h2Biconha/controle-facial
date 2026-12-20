"""Testes com entradas simuladas, sem câmera, áudio ou ações de teclado e mouse."""
import unittest
from types import SimpleNamespace as P
from unittest.mock import patch

import numpy as np

import rosto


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
        self.assertEqual(antes,self.mouse.position())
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


if __name__ == "__main__":
    unittest.main()
