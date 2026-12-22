"""Controles locais por permanência do ponteiro."""
import json
import math
import os
from pathlib import Path
from statistics import median
import tkinter as tk

import pyautogui

ARQUIVO = Path(os.getenv("LOCALAPPDATA", ".")) / "ControleFacial" / "config.json"
AJUSTES = {
    "ganho": ("Alcance", .5, 1, 15),
    "suavizacao": ("Suavização", .02, .02, 2),
    "zona": ("Zona morta", .001, 0, .05),
    "limite": ("Boca", .025, .1, 1),
    "curto": ("Clique (s)", .05, .15, .8),
    "duplo": ("Duplo (s)", .1, .9, 3),
    "pausa": ("Olhos (s)", .25, .75, 5),
    "olho": ("Limiar olhos", .01, .05, .32),
    "descanso": ("Lembrete (min)", 5, 0, 120),
}


def olhos(pontos, w, h):
    if not pontos:
        return None
    def d(a,b):
        return math.hypot((pontos[a].x-pontos[b].x)*w, (pontos[a].y-pontos[b].y)*h)
    valores = []
    for a,b,c,e,f,g in ((33,133,160,144,158,153),(362,263,385,380,387,373)):
        base = d(a,b)
        if base < 8:
            return None
        valores.append((d(c,e)+d(f,g))/(2*base))
    return max(valores), min(valores)


class Pausa:
    def __init__(self):
        self.pronto = False
        self.inicio = self.ultimo = None

    def medir(self, medidas, t, limite, tempo):
        if self.ultimo is not None and t-self.ultimo > .35:
            self.pronto, self.inicio = False, None
        self.ultimo = t
        if medidas is None or not all(map(math.isfinite, medidas)):
            self.pronto, self.inicio = False, None
        elif medidas[1] > limite+.025:
            self.pronto, self.inicio = True, None
        elif self.pronto and medidas[0] <= limite:
            if self.inicio is None:
                self.inicio = t
            if t-self.inicio >= tempo:
                self.pronto, self.inicio = False, None
                return True
        else:
            self.inicio = None
        return False


class Painel:
    def __init__(self, cursor, gesto, t):
        self.c, self.g = cursor, gesto
        self.padrao = dict(ganho=cursor.ganho, suavizacao=cursor.suavizacao, zona=cursor.zona,
                           limite=gesto.limite, curto=.25, duplo=1., pausa=2., olho=.16,
                           descanso=0, confirmar=False)
        try:
            self.dados = json.loads(ARQUIVO.read_text(encoding="utf8"))
            if not isinstance(self.dados.get("perfis"),dict):
                raise ValueError
        except (OSError, ValueError, AttributeError):
            self.dados = {"perfis":{}}
        self.perfil = str(self.dados.get("ativo","1"))
        self.pausa = Pausa()
        self.reabrir = False
        self.modo = ""
        self.arrastando = False
        self.fase = None
        self.alvo = None
        self.ultima_rolagem = self.descanso = t
        self.t = t
        self.aviso = ""
        self.ate = 0
        self.carregar()
        self.ui = tk.Tk()
        self.ui.overrideredirect(True)
        self.ui.attributes("-topmost", True)
        self.ui.configure(bg="#142333")
        self.tela("Menu")

    def carregar(self):
        self.cfg = self.padrao.copy()
        perfil = self.dados["perfis"].get(self.perfil, {})
        if not isinstance(perfil, dict):
            perfil = {}
        for k,(_,_,lo,hi) in AJUSTES.items():
            v = perfil.get(k)
            if isinstance(v,(float,int)) and lo <= v <= hi:
                self.cfg[k] = v
        self.cfg["confirmar"] = perfil.get("confirmar") is True
        a = perfil.get("amplitude")
        self.c.amplitude = a if isinstance(a,list) and len(a)==4 and all(
            isinstance(v,(int,float)) and .015 <= v <= .4 for v in a) else None
        self.aplicar()

    def aplicar(self):
        for k in ("ganho","suavizacao","zona"):
            setattr(self.c,k,self.cfg[k])
        for k in ("limite","curto","duplo","confirmar"):
            setattr(self.g,k,self.cfg[k])
        self.g.reiniciar()

    def salvar(self):
        self.dados["ativo"] = self.perfil
        self.dados["perfis"][self.perfil] = dict(self.cfg, amplitude=self.c.amplitude)
        try:
            ARQUIVO.parent.mkdir(exist_ok=True,parents=True)
            tmp = ARQUIVO.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.dados,indent=2),encoding="utf8")
            tmp.replace(ARQUIVO)
            self.mensagem("Perfil salvo")
        except OSError:
            self.mensagem("Erro ao salvar")

    def mensagem(self, msg, segundos=3):
        self.aviso, self.ate = msg, self.t+segundos

    def soltar(self):
        if self.arrastando:
            # Solte mesmo se o mouse estiver no canto de emergência.
            try:
                pyautogui.mouseUp(_pause=False)
            except pyautogui.FailSafeException:
                import ctypes
                ctypes.windll.user32.mouse_event(4,0,0,0,0)
            self.arrastando = False
        self.modo = ""
        self.fase = None
        self.g.reiniciar()

    def tela(self, pagina):
        self.pagina = pagina
        self.alvo = None
        self.liberar = self.t + .45
        self.bloqueado = None
        for item in self.ui.winfo_children():
            item.destroy()
        self.itens = {}
        def botao(nome, acao, linha, coluna=0, largura=3):
            b=tk.Label(self.ui,text=nome,font=("Segoe UI",11,"bold"),fg="white",bg="#214461",
                       pady=9,padx=9,cursor="hand2")
            b.grid(row=linha,column=coluna,columnspan=largura,sticky="nsew",padx=3,pady=2)
            self.itens[b]=acao
        if pagina=="Menu":
            botao("Menu", "Ações",0)
        elif pagina=="Ações":
            for i,n in enumerate(("Normal","Direito","Arrastar","Rolar","Precisão","Teclado","Cliques",
                                  "Calibrar","Ajustes","Pausar","Voltar")):
                botao(n,n,i)
        else:
            botao("Perfil "+self.perfil+"  ›","Perfil",0)
            for i,(k,(nome,_,_,_)) in enumerate(AJUSTES.items(),1):
                botao(" − ",(k,-1),i,0,1)
                tk.Label(self.ui,text=f"{nome}  {self.cfg[k]:g}",fg="white",bg="#142333").grid(row=i,column=1)
                botao(" + ",(k,1),i,2,1)
            botao("Duplo ao fechar: "+("sim" if self.g.confirmar else "não"),"Confirmar",10)
            botao("Salvar perfil","Salvar",11)
            botao("Voltar","Voltar",12)
        self.ui.update_idletasks()
        y=max(0,(self.ui.winfo_screenheight()-self.ui.winfo_reqheight())//2)
        self.ui.geometry(f"{self.ui.winfo_reqwidth()}x{self.ui.winfo_reqheight()}+0+{y}")
        self.ui.update()
        self.bloqueado = self.ui.winfo_containing(*self.ui.winfo_pointerxy())

    def acao(self, acao, tv):
        self.soltar()
        if isinstance(acao,tuple):
            k,sinal=acao
            _,passo,lo,hi=AJUSTES[k]
            self.cfg[k]=round(max(lo,min(hi,self.cfg[k]+sinal*passo)),4)
            self.aplicar()
            return self.tela("Ajustes")
        if acao in ("Ações","Ajustes"):
            return self.tela(acao)
        if acao=="Perfil":
            self.perfil=str(int(self.perfil)%3+1) if self.perfil in ("1","2","3") else "1"
            self.carregar()
            self.c.recalibrar()
            self.salvar()
        elif acao=="Confirmar":
            self.cfg["confirmar"]=not self.g.confirmar
            self.aplicar()
            return self.tela("Ajustes")
        elif acao=="Salvar":
            self.salvar()
        elif acao=="Precisão":
            self.c.alternar_ajuste_fino()
        elif acao=="Cliques":
            self.g.alternar()
        elif acao=="Teclado":
            tv.alternar()
        elif acao=="Pausar":
            self.c.alternar()
        elif acao=="Calibrar":
            self.c.recalibrar()
            self.fase=0
            self.inicio=self.t
            self.medidas=[]
            self.amp=[]
        elif acao in ("Direito","Arrastar","Rolar"):
            self.modo=acao
            self.mensagem(acao)
        self.tela("Menu")

    def calibrar(self,nariz,valor):
        if self.c.origem is None:
            self.inicio=self.t
            return self.c.atualizar(nariz,self.t)
        self.c.tempo=self.t
        nome=("DIREITA","ESQUERDA","CIMA","BAIXO","ABRA A BOCA")[self.fase]
        if self.t-self.inicio > 1.5:
            if self.fase==4:
                if valor is not None:
                    self.medidas.append(valor)
            else:
                dx,dy=nariz.x-self.c.origem[0],nariz.y-self.c.origem[1]
                self.medidas.append((dx,-dx,-dy,dy)[self.fase])
        if self.t-self.inicio >= 3:
            v=median(self.medidas) if self.medidas else 0
            if self.fase<4:
                self.amp.append(v if .015<=v<=.4 else .1)
            else:
                self.c.amplitude=self.amp
                if v>.22:
                    self.cfg["limite"]=round(min(.9,v*.75),3)
                self.aplicar()
                self.salvar()
                self.fase=None
                self.c.congelar()
                return "CALIBRADO"
            self.medidas=[]
            self.inicio=self.t
            self.fase+=1
        return nome+" "+str(math.ceil(3-self.t+self.inicio))+"s"

    def quadro(self,t,pontos,w,h,nariz,valor,tv):
        self.t=t
        self.ui.update()
        if self.pausa.medir(olhos(pontos,w,h),t,self.cfg["olho"],self.cfg["pausa"]):
            self.soltar()
            self.c.alternar()
            self.reabrir = True
            if self.c.ajuste_fino:
                self.c.alternar_ajuste_fino()
            tv.fechar()
            self.tela("Menu")
            self.g.reiniciar()
            return "RETOMANDO" if self.c.ativo else "PAUSADO"
        if self.reabrir and not self.pausa.pronto:
            return "ABRA OS OLHOS" if self.c.ativo else "PAUSADO"
        self.reabrir = False
        if self.pausa.inicio is not None:
            self.alvo=None
            self.g.reiniciar()
            return "OLHOS "+str(round(t-self.pausa.inicio,1))+"s"
        if not self.c.ativo or nariz is None:
            self.soltar()
            self.alvo=None
            return None
        if self.fase is not None:
            return self.calibrar(nariz,valor)
        if self.c.origem is None or tv.em_modo_teclado():
            return None
        if self.modo=="Rolar":
            if self.g.atualizar(valor,t>=self.g.aviso_ate,t):
                self.soltar()
                self.c.congelar()
                return "NORMAL"
            dy=nariz.y-self.c.origem[1]
            if abs(dy)>.022 and t-self.ultima_rolagem>.22 and self.g.inicio is None:
                pyautogui.scroll(-2 if dy>0 else 2,_pause=False)
                self.ultima_rolagem=t
            return "ROLAR"
        b=self.ui.winfo_containing(*self.ui.winfo_pointerxy())
        if b != self.bloqueado:
            self.bloqueado = None
        if b not in self.itens:
            if self.alvo:
                self.alvo.configure(bg="#214461")
                self.alvo=None
        elif not self.arrastando:
            self.g.reiniciar()
            if self.t >= self.liberar and b != self.bloqueado:
                if self.alvo!=b:
                    if self.alvo:
                        self.alvo.configure(bg="#214461")
                    self.alvo,self.desde=b,t
                    b.configure(bg="#087e79")
                elif t-self.desde>=1.1:
                    self.acao(self.itens[b],tv)
                    return "MENU"
        if self.cfg["descanso"] and t-self.descanso>=60*self.cfg["descanso"]:
            self.mensagem("Pausa para descanso?",8)
            self.descanso=t
        return None
