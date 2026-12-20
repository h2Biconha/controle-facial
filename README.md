# Controle facial pela webcam

Controle o ponteiro com movimentos da cabeça e faça cliques simples e duplos abrindo a boca. Este protótipo de acessibilidade usa uma webcam e processa as imagens localmente, sem gravar vídeo nem acessar o microfone.

**[Baixar ControleFacial.exe para Windows x64](https://github.com/h2Biconha/controle-facial/releases/latest/download/ControleFacial.exe)** · [Versões e arquivos de verificação](https://github.com/h2Biconha/controle-facial/releases)

## Abrir pelo Windows

Abra **ControleFacial.exe**. O arquivo inclui o Python e o modelo facial. A inicialização pode levar alguns segundos. O programa impede que duas instâncias controlem o mouse na mesma sessão do Windows.

A câmera, o cursor e o gesto da boca iniciam automaticamente. Enquanto aparece **CALIBRANDO**, mantenha a cabeça numa posição confortável por 2,5 segundos. A cruz azul-clara marca o centro calibrado e o losango amarelo mostra a posição filtrada. A calibração reinicia se o rosto sumir antes de terminar.

**O clique pela boca começa ligado.** Comece com a boca fechada. Abra a boca quando o ponteiro estiver sobre o alvo.

- Menos de 0,25 segundo não gera clique.
- De 0,25 a 1 segundo, feche a boca para um clique simples.
- Mais de 1 segundo gera um clique duplo, sem repetir enquanto a boca continuar aberta.

Feche a boca e aguarde um segundo antes de repetir. Evite apontar para Enviar ou outros botões sensíveis enquanto testa. Um clique intencional ou acidental nesses botões tem o efeito normal do aplicativo.

## Rastreamento e segurança

Use **M** para alternar entre a visualização reduzida e a malha completa. A detecção é a mesma nos dois modos. Os 13 pontos laranja no nariz e nos cantos dos olhos controlam o cursor. O programa calcula a mediana dos deslocamentos horizontais e verticais separadamente para reduzir a influência de pontos instáveis. O círculo laranja indica a posição combinada. Os lábios são usados apenas para o clique.

Conversar ou bocejar pode causar cliques involuntários. Ajuste o protótipo com a pessoa que vai usá-lo em uma janela de teste, longe de botões sensíveis. Sem rosto, o controle congela. Os atalhos funcionam com a janela da câmera em foco.

| Tecla | Ação |
| --- | --- |
| P | Pausar ou retomar o ponteiro e os cliques |
| C | Ligar ou desligar apenas o clique pela boca |
| M | Mostrar ou ocultar a malha completa |
| Q ou Esc | Encerrar |

## Ajustes individuais

Para ajustar os parâmetros, abra o PowerShell na pasta do executável. Use ponto nos valores decimais.

```powershell
.\ControleFacial.exe --sensibilidade 5.0 --suavizacao 0.24 --zona 0.004 --calibracao 2.5 --limite-boca 0.30
```

- **Alcance** — com ganho 5.0, deslocar o nariz cerca de 10% da largura ou altura da imagem a partir do centro alcança a borda correspondente. Aumente para 6.0 se o movimento exigido for grande. A curva é mais suave no centro.
- **Estabilidade** — o filtro usa a mediana de cinco quadros e responde mais rápido a movimentos amplos. A zona morta reduz o tremor em repouso e deixa o ponteiro terminar a aproximação depois que ele começa a se mover. Experimente `--suavizacao 0.32` para mais estabilidade ou `--zona 0.002` para apontar em alvos pequenos. Ajuste uma coisa por vez.
- **Vídeo** — a largura máxima padrão é 960 pixels. Imagens menores mantêm o tamanho original. Use `--largura-maxima 640` em máquinas mais lentas ou `--largura-maxima 0` para manter a resolução recebida da câmera.
- **Calibração** — use `--calibracao 4` para observar a postura por mais tempo. A referência fica fixa até reiniciar. Sem rosto, o ponteiro congela. Ao retornar, a velocidade aumenta gradualmente. Há um pixel de margem para os cantos de proteção do PyAutoGUI.
- **Boca** — a abertura é a distância entre os lábios dividida pela largura da boca. O padrão é 0.30. Para exigir uma abertura maior, use `--limite-boca 0.35`. A medida deve voltar a 70% do limite ou menos para rearmar.

## Desenvolvimento no Windows

Use Python 3.14 x64 e PowerShell na pasta do projeto. O modelo Face Landmarker do MediaPipe é baixado diretamente do repositório de modelos do Google.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Invoke-WebRequest https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task -OutFile face_landmarker.task
.\.venv\Scripts\python.exe -B test_acesso.py
.\.venv\Scripts\python.exe rosto.py
```

Os testes de `test_acesso.py` simulam o mouse e a câmera. O último comando acima inicia o controle real. Para gerar o executável e testar o carregamento do modelo com uma imagem vazia, sem webcam nem cliques, execute

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.22.3
.\compilar.ps1
Start-Process .\release\ControleFacial.exe -ArgumentList '--teste' -Wait -PassThru | Select-Object ExitCode
```

## Se a câmera falhar

Feche outros aplicativos de vídeo. Em Configurações > Privacidade e segurança > Câmera, permita o acesso à câmera e o acesso de aplicativos da área de trabalho. Verifique a tampa da lente e teste no aplicativo Câmera do Windows. Feche o aplicativo antes de tentar novamente. Se houver outra webcam, execute `.\ControleFacial.exe --camera 1`.

Os avisos e licenças das dependências estão em [AVISOS.txt](AVISOS.txt).
