# Controle facial pela webcam

Controle o ponteiro com movimentos da cabeça e faça cliques simples e duplos abrindo a boca. Este protótipo de acessibilidade usa uma webcam e processa as imagens localmente, sem gravar vídeo nem acessar o microfone.

**[Baixar para Windows x64](https://github.com/h2Biconha/controle-facial/releases/latest/download/ControleFacial.exe)** · [Guia de uso e falhas conhecidas](GUIA_E_FALHAS.md) · [Histórico de versões](https://github.com/h2Biconha/controle-facial/releases)

## Primeiro uso

Teste em uma área sem botões de envio ou exclusão. Os cliques pela boca começam ligados. Antes de arrastar arquivos, confira se a pausa pelos olhos funciona. Mantenha os cliques ligados ao usar a rolagem para conseguir sair pelo gesto.

Abra **ControleFacial.exe**. O arquivo inclui o Python e o modelo facial. A inicialização pode levar alguns segundos. O programa impede que duas instâncias controlem o mouse na mesma sessão do Windows.

A câmera, o cursor e o gesto da boca iniciam automaticamente. Enquanto aparece **CALIBRANDO**, mantenha a cabeça numa posição confortável por 2,5 segundos. A cruz azul-clara marca o centro calibrado e o losango amarelo mostra a posição filtrada. A calibração reinicia se o rosto sumir antes de terminar.

**O clique pela boca começa ligado.** Comece com a boca fechada. Abra a boca quando o ponteiro estiver sobre o alvo.

- Menos de 0,25 segundo não gera clique.
- De 0,25 a 1 segundo, feche a boca para um clique simples.
- Mais de 1 segundo gera um clique duplo, sem repetir enquanto a boca continuar aberta.

Feche a boca e aguarde um segundo antes de repetir. Evite apontar para Enviar ou outros botões sensíveis enquanto testa. Um clique intencional ou acidental nesses botões tem o efeito normal do aplicativo.

## Pausa sem teclado e menu lateral

**Para pausar, abra os olhos e depois mantenha os dois fechados por 2 segundos.** Reabra e repita para retomar. A pausa pelos olhos também desativa a precisão fina. A contagem só funciona se o programa enxergar o rosto e distinguir os olhos. Teste primeiro em uma área sem botões importantes, com outra pessoa disponível para pressionar P se necessário. O movimento fica suspenso enquanto os olhos são detectados como fechados.

Aponte para **Menu**, à esquerda da tela, e permaneça sobre a opção por 1,1 segundo. Não é necessário clicar. A opção destacada muda de cor. Se uma nova opção aparecer sob o ponteiro, saia dela e volte para selecionar. Para voltar ao modo comum, escolha **Normal**.

| Ação | Como usar |
| --- | --- |
| Direito | O próximo gesto de boca faz um clique direito e retorna ao normal. |
| Arrastar | Selecione sobre o objeto com a boca, mova a cabeça e repita o gesto para soltar. A pausa, a perda do rosto ou a falha de imagem libera o botão. |
| Rolar | Incline para cima ou para baixo. Volte ao centro para parar e use a boca para sair. |
| Precisão | Alterna o movimento fino. |
| Cliques | Liga ou desliga os cliques pela boca. |
| Teclado | Ativa ou desativa a abertura automática ao clicar em um campo. |
| Calibrar | Mantenha a posição neutra e siga os avisos de direita, esquerda, cima, baixo e abertura da boca. Cada etapa dura 3 segundos. Faça movimentos confortáveis. Uma amplitude fora da faixa de medição usa o valor padrão. O perfil é salvo ao terminar. |
| Ajustes | Use − e + para alterar os valores. O botão Perfil alterna entre três perfis. Salve antes de trocar. |
| Pausar | Interrompe o controle. Retome com os olhos ou com P. |

As configurações ficam em `%LOCALAPPDATA%\ControleFacial\config.json`. Os valores salvos têm prioridade sobre os parâmetros equivalentes da linha de comando. O arquivo guarda medidas de alcance e ajustes, sem imagens ou texto digitado. O tempo e o limiar dos olhos são ajustáveis. O lembrete visual de descanso começa desligado (0 minutos). Para avaliar fadiga, experimente sessões curtas e observe esforço, erros e necessidade de pausas com a pessoa usuária. Interrompa se houver desconforto.

Em **Ajustes**, ative **Duplo ao fechar** para só confirmar um gesto longo quando fechar a boca. Na configuração padrão o duplo ocorre ao passar de 1 segundo. O programa cancela aberturas muito irregulares e inibe o início de gestos se o cursor ainda estiver longe do alvo. Conversas e bocejos ainda podem provocar cliques.

## Teclado facial

Na grade padrão, vire a cabeça para avançar uma tecla na direção desejada. Volte à posição neutra e abra a boca para selecionar. Use X para fechar. MAI alterna maiúsculas, ÁÉ abre acentos e símbolos, ESP insere espaço e APG apaga.

As primeiras três posições da linha superior podem oferecer palavras de um pequeno dicionário local. Ao selecionar uma sugestão, o teclado completa a palavra e acrescenta espaço. Para recuperar os números, termine a palavra ou apague o prefixo. A previsão usa apenas letras digitadas pela grade. Não lê o conteúdo do aplicativo.

**ENT exige uma segunda seleção na mesma tecla em até 4 segundos.** Pode enviar mensagens. A grade confere a janela e a identidade do campo antes de inserir texto. Se a identidade mudar, fecha a grade. Não abre em campos de senha identificados. Aplicativos que não expõem esses dados ao Windows podem não funcionar. A verificação não distingue conversas que reutilizam o mesmo campo.

Use `--teclado desligado` para desativar a abertura automática. As opções `--teclado osk` e `--teclado tabtip` abrem teclados do Windows, que não incluem as proteções e sugestões da grade.

## Rastreamento e segurança

Use **M** para alternar entre a visualização reduzida e a malha completa. A detecção é a mesma nos dois modos. Os 13 pontos laranja no nariz e nos cantos dos olhos controlam o cursor. O programa calcula a mediana dos deslocamentos horizontais e verticais separadamente para reduzir a influência de pontos instáveis. O círculo laranja indica a posição combinada. Os lábios são usados apenas para o clique.

Conversar ou bocejar pode causar cliques involuntários. Ajuste o protótipo com a pessoa que vai usá-lo em uma janela de teste, longe de botões sensíveis. Sem rosto, o controle congela. Os atalhos funcionam com a janela da câmera em foco.

| Tecla | Ação |
| --- | --- |
| P | Pausar ou retomar o ponteiro e os cliques |
| C | Ligar ou desligar apenas o clique pela boca |
| K | Ligar ou desligar a abertura automática do teclado |
| F | Ativar ou desativar o ajuste fino (precisão 0,40× ancorada) |
| R | Recalibrar a posição neutra do rosto |
| M | Mostrar ou ocultar a malha completa |
| Q ou Esc | Encerrar |

## Ajustes individuais

Para ajustar os parâmetros, abra o PowerShell na pasta do executável. Use ponto nos valores decimais.

```powershell
.\ControleFacial.exe --sensibilidade 5.0 --suavizacao 0.24 --beta 28.0 --zona 0.004 --calibracao 2.5 --limite-boca 0.30
```

- **Alcance** — com ganho 5.0, deslocar o nariz cerca de 10% da largura ou altura da imagem a partir do centro alcança a borda correspondente. Aumente para 6.0 se o movimento exigido for grande. A curva é mais suave no centro. A distância interocular normaliza o deslocamento se você aproximar ou afastar o rosto.
- **Estabilidade e precisão** — o filtro combina mediana de cinco quadros com **filtro 1€** (ultraestável em repouso e rápido em movimentos amplos), coordenadas em ponto flutuante e zona morta radial/elíptica para mira diagonal fluida. Use `--suavizacao 0.32` para mais firmeza em repouso, `--beta 40` para resposta ainda mais rápida em gestos amplos ou `--zona 0.002` para alvos muito pequenos. Ajuste uma coisa por vez. O atalho **F** reduz a sensibilidade a 40% a partir da posição atual sem dar salto no cursor.
- **Vídeo** — a largura máxima padrão é 960 pixels, reduzida com interpolação `INTER_AREA`. Imagens menores mantêm o tamanho original. Use `--largura-maxima 640` em máquinas mais lentas ou `--largura-maxima 0` para manter a resolução recebida da câmera. No Windows, se o backend padrão falhar, o programa tenta DirectShow (`CAP_DSHOW`) e tenta reconectar a cada 15 falhas de leitura, até o limite de 60. Uma reconexão exige nova calibração.
- **Calibração** — a calibração descarta piscadas e picos com média aparada por MAD. Use `--calibracao 4` para observar a postura por mais tempo, ou pressione **R** para recalibrar sem reiniciar. Sem rosto, o ponteiro congela; ao retornar, a velocidade aumenta gradualmente. Há um pixel de margem para os cantos de proteção do PyAutoGUI.
- **Boca** — a abertura é a distância 3D entre os lábios dividida pela largura 3D da boca (compensando giros laterais da cabeça e ignorando ângulos extremos). O padrão é 0.30. A barra no topo da janela mostra a medida ao vivo, a marca de rearme (70% do limite) e o limite de clique. Para exigir uma abertura maior, use `--limite-boca 0.35`.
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
