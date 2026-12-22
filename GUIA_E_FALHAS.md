# Controle Facial | Guia de operação e revisão de falhas

Este guia acompanha a versão 1.1.0. As falhas conhecidas incluem passos para reproduzir o problema, alternativas de uso e propostas de correção.

## Antes de usar

O ponteiro e os cliques começam ativos. Faça o primeiro teste em um documento vazio, longe de botões que enviem mensagens, apaguem arquivos ou confirmem operações. A pausa facial depende da câmera. Teste-a antes do arraste. Para a primeira sessão, combine com uma pessoa de apoio como interromper o controle caso os olhos não sejam reconhecidos.

**Para interromper** abra os olhos, feche ambos por pelo menos dois segundos e confira se aparece PAUSADO. Reabra antes de repetir para retomar. Se isso falhar, com a janela da câmera em foco pressione P para pausar ou Esc para sair. A tecla C alterna apenas os cliques. Se a câmera estiver travada, a janela pode demorar a responder. Não conte com o gesto como única forma de parada.

## Passo a passo

| Passo | O que acontece | O que observar |
|---|---|---|
| 1. Abrir | Execute ControleFacial.exe. Ele carrega as bibliotecas, lê as opções e impede duas sessões simultâneas. | Se indicar que já está aberto, procure a janela existente. A primeira abertura pode demorar. |
| 2. Iniciar o modelo | O MediaPipe carrega o Face Landmarker local no modo vídeo para um rosto. | O executável inclui o modelo. Na execução por Python, face_landmarker.task deve estar junto de rosto.py. |
| 3. Abrir a câmera | Tenta a câmera 0 e, se a abertura falhar no Windows, tenta DirectShow. | Se não abrir, feche outros apps de vídeo e verifique a permissão de câmera para aplicativos da área de trabalho. Outra entrada pode ser testada com --camera 1. |
| 4. Carregar preferências | O programa cria o cursor, o detector da boca, o teclado e o painel. Lê o perfil salvo em %LOCALAPPDATA%\ControleFacial\config.json. | O perfil pode substituir valores da linha de comando. Um arquivo inválido pode fazer o programa voltar aos padrões. |
| 5. Preparar vídeo | Cada quadro é reduzido proporcionalmente se ultrapassar 960 pixels de largura, espelhado e convertido para RGB. | O movimento deve acompanhar seu lado direito e esquerdo. Verifique se o driver também está espelhando a câmera. |
| 6. Detectar o rosto | O programa compara 13 referências do nariz e dos olhos com a referência inicial. Usa a mediana e compensa mudanças de distância entre os olhos. | O círculo laranja indica a posição combinada. M mostra a malha completa. A mandíbula não é usada para mover o cursor. |
| 7. Calibrar o centro | Mantenha uma postura neutra por 2,5 segundos. O programa descarta picos de posição e calcula o centro. | A cruz indica a referência e o losango indica a posição filtrada. Se começar em posição ruim, use R. |
| 8. Mover | A mediana de cinco quadros e o filtro One Euro reduzem tremores. A zona morta evita pequenos deslocamentos. O ponteiro acelera gradualmente. | F alterna a precisão fina, com ganho de 40% a partir da posição atual. A tela principal tem um pixel de margem nos cantos. |
| 9. Verificar os olhos | O programa compara a abertura de cada olho com sua largura. Os dois devem estar abertos antes de iniciar uma pausa. | Com padrão de 0,16, a reativação exige ambos acima de 0,185. Perda de rastreamento ou intervalo superior a 0,35 s interrompe a contagem. |
| 10. Preparar o clique | Feche a boca e aponte. O programa divide a abertura dos lábios pela largura da boca, considerando profundidade. Pode rejeitar um giro lateral forte. | A barra marca a abertura. O padrão é 0,30 para iniciar e até 0,21 para rearmar. Aguarde o cursor estabilizar. |
| 11. Clicar | Abra por 0,25 a 1 segundo e feche para um clique simples. Mais de 1 segundo gera duplo. O ponteiro é fixado durante o gesto. | O anel indica o tempo. Para repetir, aguarde um segundo e feche a boca. Ative Duplo ao fechar para adiar a confirmação. |
| 12. Acessar o menu | Pare sobre Menu na esquerda por 1,1 segundo. Faça o mesmo sobre a opção desejada. | Se o botão apareceu debaixo do cursor, saia dele e volte. A seleção ocorre por permanência, sem abrir a boca. |
| 13. Escrever | Um clique facial em campo editável agenda a inspeção do foco. A grade direciona a cabeça para o teclado e suspende o ponteiro comum. | Volte ao centro entre movimentos. A boca confirma a tecla. X fecha a grade. Confira o campo de destino antes de cada frase. |
| 14. Perder o rosto | O cursor congela e o painel cancela o gesto e solta o arraste. Ao voltar, há estabilização. | A câmera não identifica quem é a pessoa. Evite ter outro rosto entrando no enquadramento. |
| 15. Recuperar o vídeo | Quadro inválido cancela gestos e fecha a grade. O programa tenta reabrir após 15, 30 e 45 falhas consecutivas. Ao atingir 60, encerra com erro. | São contagens de quadros, não segundos. Uma leitura bloqueada pelo driver pode levar mais tempo. |
| 16. Encerrar | Com a câmera em foco, pressione Q ou Esc ou feche a janela. O encerramento normal solta o botão, fecha o painel e a grade e libera a câmera. | Não há comando de voz nem opção de encerrar no painel. Fechar a grade pelo X não encerra o programa. |

## Menu e ajustes

- **Normal / Voltar** saem da opção atual. **Direito** prepara um único clique direito pelo gesto. Teste em uma área vazia.
- **Arrastar** segura o botão esquerdo com um gesto e solta com outro. Mantenha o rosto visível. A perda do rosto solta o objeto na posição atual, o que pode concluir uma transferência.
- **Rolar** usa a inclinação vertical. Volte ao centro para interromper o movimento e use a boca para sair. Não entre com os cliques desativados.
- **Precisão**, **Teclado** e **Cliques** alternam esses recursos. A tecla K alterna a abertura automática do teclado. O modo fino também é desligado pela pausa facial.
- **Calibrar** pede centro, direita, esquerda, cima, baixo e boca. Após o centro, cada etapa dura 3 s e usa a parte final da medição. Não force a amplitude. Uma direção fora de 0,015 a 0,4 recebe o padrão de 0,1. Ao final, o programa salva o perfil. R refaz apenas a referência neutra.
- **Ajustes** permite variar alcance, suavização, zona morta, abertura da boca, duração dos cliques, duração e limiar da pausa, lembretes e confirmação do duplo. Salve antes de trocar entre os três perfis. Altere um parâmetro por vez.
- **Pausar** interrompe o controle. Para voltar, use o gesto dos olhos ou P. O lembrete de descanso é visual e não pausa o programa sozinho.

## Teclado e privacidade

A grade padrão tem cinco linhas e onze colunas. Use MAI para maiúsculas, ÁÉ para acentos, ESP para espaço e APG para apagar. As primeiras posições numéricas podem virar sugestões. A grade usa um vocabulário local pequeno e apenas o prefixo digitado nela. O programa não grava vídeo nem abre o microfone.

A grade consulta a janela, o controle e a identidade do elemento antes de inserir. Se o destino não puder ser confirmado, ela pode fechar. Campos reconhecidos como senha são bloqueados. ENT exige uma segunda seleção em até quatro segundos e pode enviar mensagens. Os teclados externos osk e tabtip não têm as mesmas proteções. Mesmo na grade, dois chats que reutilizam exatamente o mesmo campo podem parecer o mesmo destino.

## Falhas e casos de borda

### Reproduzidos em simulações adicionais

| Prioridade | Como reproduzir e efeito | Contorno imediato | Correção sugerida |
|---|---|---|---|
| Alta | Desligar Cliques e entrar em Rolar. A rolagem funciona, mas a boca não encerra o modo. O código retorna antes de processar o menu. | Centralize a cabeça. Use a pausa facial, depois retome. Com o teclado físico, P pausa e cancela o modo. | Separar o gesto de saída do detector de clique ou impedir a entrada nesse estado. Ver painel.py, quadro. |
| Alta | Com a boca fechada, passar para 0,31 e manter 0,24 por mais de 1 s. Com limite de 0,30, ocorreu clique duplo sem manter a abertura inicial. | Feche completamente. Desative Cliques em conversas. Duplo ao fechar adia a ação, mas não cancela esse caso. | Exigir uma duração contínua acima do limite para o duplo e cancelar gestos ambíguos. Ver rosto.py, GestoBoca.atualizar. |
| Alta | Durante o arraste, fechar os olhos. O ponteiro para na contagem, mas o botão continua pressionado até a pausa ser reconhecida. | Se possível, solte o arraste no destino antes de pausar. Não arraste arquivos reais no primeiro teste. | Exibir claramente que o botão continua pressionado e oferecer cancelamento acessível. Ver painel.py, quadro e soltar. |
| Média | Digitar a letra A. As sugestões agora, ajuda e alimentação substituem as posições 1, 2 e 3. | Finalize a palavra ou apague o prefixo. | Criar uma linha exclusiva para sugestões. Ver teclado.py, codigo_em. |

### Riscos identificados na leitura do código

- **Pausa indisponível com vídeo travado.** Sem quadros válidos, o programa não processa os olhos. Durante falhas de leitura, também pode pular o processamento das teclas. Uma opção de parada independente da câmera seria prioritária.
- **Retomada difícil.** Se o limiar dos olhos não corresponder à pessoa, o estado de reabertura pode continuar bloqueando o movimento. Teste antes de depender do recurso e mantenha apoio disponível.
- **Arraste e troca de foco.** Ao soltar o botão por falha, o sistema pode deixar o objeto no destino errado. A grade também não consegue desfazer texto já inserido em outro campo. Teste com conteúdo descartável.
- **Perfil ou calibração incorretos.** Uma medição ruim pode substituir o alcance anterior. Salve uma cópia de config.json antes de uma calibração experimental. Se surgir Erro ao salvar, confira a permissão da pasta e o espaço livre.
- **Painel inacessível.** Com precisão fina ou alcance pequeno, a borda esquerda pode ficar distante. Desative F ou faça a pausa facial e retome. Em tela pequena ou escala alta do Windows, verifique se os botões inferiores estão visíveis.
- **Foco e Enter.** O Windows pode manter o mesmo campo após trocar de conversa. Feche a grade antes de mudar de conversa. Para evitar o risco de envio, não confirme ENT em aplicativos de mensagem.

## Roteiro para testar com a pessoa usuária

1. Prepare um documento vazio. Registre o perfil, a iluminação e a distância da câmera. Deixe uma segunda pessoa disponível para interromper.
2. Calibre em postura confortável. Teste pausa e retomada três vezes antes de clicar. Se a pausa falhar, interrompa o teste.
3. Aponte para alvos grandes no centro e nas bordas. Observe tremor, tempo de chegada e esforço. Compare o modo normal com F.
4. Faça cinco cliques simples e dois duplos em um local inofensivo. Anote cliques extras e gestos ignorados. Teste o cancelamento ao perder o rosto sem arrastar nada.
5. Digite palavras fictícias no Bloco de Notas. Troque para outro documento vazio e confira se a grade bloqueia a entrada fora do campo original. Não use senhas ou mensagens reais.
6. Teste rolagem e, por último, arraste apenas um elemento descartável. Registre o esforço e peça à pessoa que indique se quer parar. Não há duração de uso validada.

## Evidência e limites

Os 44 testes de test_acesso.py passaram na revisão. Para repeti-los no PowerShell, na pasta do projeto, execute `.\.venv\Scripts\python.exe -B test_acesso.py`. Os casos adicionais acima foram investigados separadamente. Nenhum clique, tecla ou envio real foi executado nesta revisão. A câmera física, o comportamento em outros computadores e o conforto prolongado não foram validados.

Código de referência: rosto.py controla câmera, rastreamento e cliques. painel.py gerencia olhos, menu, arraste e perfis. teclado.py controla a grade e o destino de entrada. As rotinas de teste ficam em test_acesso.py.
