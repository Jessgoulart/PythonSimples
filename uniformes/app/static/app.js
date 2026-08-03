/* Rouparia — PWA de controle de uniformes hospitalares.
   Sem framework nem build: o app precisa subir em qualquer tablet do hospital,
   inclusive nos antigos, e continuar funcionando quando o Wi-Fi da ala cair. */

// ----------------------------------------------------------------- Utilidades
const $ = (seletor, raiz = document) => raiz.querySelector(seletor);
const $$ = (seletor, raiz = document) => [...raiz.querySelectorAll(seletor)];

const escapar = (texto) =>
  String(texto ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const dinheiro = (valor) =>
  (Number(valor) || 0).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });

const dataHora = (iso) => (iso ? new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }) : "—");

function avisar(mensagem, tipo = "info", duracao = 4200) {
  const elemento = document.createElement("div");
  elemento.className = `aviso ${tipo}`;
  elemento.textContent = mensagem;
  $("#avisos").append(elemento);
  setTimeout(() => elemento.remove(), duracao);
}

// --------------------------------------------------------------------- Estado
const estado = {
  token: localStorage.getItem("rouparia:token") || "",
  operador: null,
  itens: [],
  colaboradores: [],
  setores: [],
};

const podeGerir = () => ["GESTOR", "ADMIN"].includes(estado.operador?.papel);

// ------------------------------------------------------------------- API HTTP
async function api(caminho, opcoes = {}) {
  const cabecalhos = { ...(opcoes.headers || {}) };
  if (estado.token) cabecalhos.Authorization = `Bearer ${estado.token}`;
  if (opcoes.json !== undefined) {
    cabecalhos["Content-Type"] = "application/json";
    opcoes.body = JSON.stringify(opcoes.json);
    opcoes.method = opcoes.method || "POST";  // GET com corpo é rejeitado pelo fetch
  }

  const resposta = await fetch(caminho, { ...opcoes, headers: cabecalhos });
  if (resposta.status === 401 && estado.operador) {
    encerrarSessao();
    throw new Error("Sessão expirada — entre novamente.");
  }
  if (!resposta.ok) {
    let detalhe = `Falha ${resposta.status}`;
    try {
      const corpo = await resposta.json();
      detalhe = typeof corpo.detail === "string" ? corpo.detail
        : corpo.detail?.erro ? `${corpo.detail.erro}: ${(corpo.detail.divergencias || []).join(" ")}`
        : JSON.stringify(corpo.detail ?? corpo);
    } catch { /* resposta sem JSON */ }
    throw new Error(detalhe);
  }
  const tipo = resposta.headers.get("content-type") || "";
  return tipo.includes("application/json") ? resposta.json() : resposta;
}

// ------------------------------------------------- Fila offline (IndexedDB)
const FILA_BD = "rouparia-fila";

function abrirBanco() {
  return new Promise((resolver, rejeitar) => {
    const pedido = indexedDB.open(FILA_BD, 1);
    pedido.onupgradeneeded = () => pedido.result.createObjectStore("pendentes", { keyPath: "chave" });
    pedido.onsuccess = () => resolver(pedido.result);
    pedido.onerror = () => rejeitar(pedido.error);
  });
}

async function comLoja(modo, acao) {
  const banco = await abrirBanco();
  return new Promise((resolver, rejeitar) => {
    const transacao = banco.transaction("pendentes", modo);
    const pedido = acao(transacao.objectStore("pendentes"));
    pedido.onsuccess = () => resolver(pedido.result);
    pedido.onerror = () => rejeitar(pedido.error);
  });
}

const enfileirar = (registro) => comLoja("readwrite", (loja) => loja.put(registro));
const listarFila = () => comLoja("readonly", (loja) => loja.getAll());
const removerDaFila = (chave) => comLoja("readwrite", (loja) => loja.delete(chave));

async function atualizarSeloFila() {
  const pendentes = await listarFila().catch(() => []);
  const selo = $("#selo-fila");
  selo.hidden = pendentes.length === 0;
  selo.textContent = `${pendentes.length} na fila`;
}

/** Reenvia o que foi registrado sem rede. A chave de idempotência impede duplicata. */
async function escoarFila() {
  if (!navigator.onLine || !estado.token) return;
  const pendentes = await listarFila().catch(() => []);
  let enviados = 0;

  for (const pendente of pendentes) {
    const formulario = new FormData();
    for (const [campo, valor] of Object.entries(pendente.campos)) {
      if (valor !== null && valor !== undefined && valor !== "") formulario.append(campo, valor);
    }
    formulario.append("foto", pendente.foto, "bancada.jpg");
    if (pendente.assinatura) formulario.append("assinatura", pendente.assinatura, "assinatura.png");

    try {
      await api(pendente.rota, { method: "POST", body: formulario });
      await removerDaFila(pendente.chave);
      enviados += 1;
    } catch (erro) {
      // 4xx é definitivo (PIN errado, estoque insuficiente): tirar da fila e avisar.
      if (/^Falha 5/.test(erro.message) || !navigator.onLine) break;
      await removerDaFila(pendente.chave);
      avisar(`Registro offline recusado: ${erro.message}`, "erro", 9000);
    }
  }

  if (enviados) avisar(`${enviados} registro(s) offline sincronizado(s).`, "ok");
  atualizarSeloFila();
}

// ------------------------------------------------------------ Autenticação
async function entrar(evento) {
  evento.preventDefault();
  const dados = new FormData(evento.target);
  const erro = $("#erro-login");
  erro.hidden = true;

  try {
    const resposta = await api("/api/auth/login", {
      json: { login: dados.get("login"), senha: dados.get("senha") },
    });
    estado.token = resposta.token;
    estado.operador = resposta.operador;
    localStorage.setItem("rouparia:token", resposta.token);
    await iniciarAplicacao();
  } catch (falha) {
    erro.textContent = falha.message;
    erro.hidden = false;
  }
}

function encerrarSessao() {
  estado.token = "";
  estado.operador = null;
  localStorage.removeItem("rouparia:token");
  $("#aplicacao").hidden = true;
  $("#tela-login").hidden = false;
}

async function iniciarAplicacao() {
  estado.operador = await api("/api/auth/eu");
  $("#tela-login").hidden = true;
  $("#aplicacao").hidden = false;
  $("#nome-operador").textContent = `${estado.operador.nome} · ${estado.operador.papel.toLowerCase()}`;

  const visao = await api("/api/visao/provedor").catch(() => ({ provedor: "?" }));
  const selo = $("#selo-ia");
  selo.textContent = visao.provedor === "claude" ? "IA Claude" : "IA local";
  selo.title = visao.provedor === "claude"
    ? `Conferência visual por ${visao.modelo}`
    : "Conferência por segmentação local (sem rede). Conta volumes, não identifica o tipo da peça.";

  await Promise.all([carregarItens(), carregarColaboradores(), carregarSetores()]);
  montarOperacao($("#painel-entrega"));
  montarOperacao($("#painel-devolucao"));
  await escoarFila();
}

// ------------------------------------------------------------ Dados básicos
async function carregarItens() { estado.itens = await api("/api/itens"); }
async function carregarSetores() { estado.setores = await api("/api/setores"); }
async function carregarColaboradores(busca = "") {
  estado.colaboradores = await api(`/api/colaboradores?busca=${encodeURIComponent(busca)}`);
  return estado.colaboradores;
}

// ==========================================================================
// Assistente de Entrega / Devolução
// ==========================================================================
function montarOperacao(painel) {
  const operacao = painel.dataset.operacao;
  const entrega = operacao === "ENTREGA";

  painel.innerHTML = `
    <div class="etapas">
      <section class="etapa" data-etapa="1" data-estado="ativa">
        <header class="etapa-cabecalho">
          <span class="etapa-numero">1</span>
          <span class="etapa-titulo">Identificar colaborador</span>
          <span class="etapa-resumo" data-resumo="colaborador"></span>
        </header>
        <div class="etapa-corpo">
          <div class="barra-ferramentas">
            <input type="search" data-campo="busca" placeholder="Nome, matrícula ou leia o crachá…" />
            <button class="botao secundario" data-acao="ler-cracha">📷 Ler crachá</button>
          </div>
          <div class="grade-cartoes" data-lista="colaboradores"></div>
        </div>
      </section>

      <section class="etapa" data-etapa="2" data-estado="bloqueada">
        <header class="etapa-cabecalho">
          <span class="etapa-numero">2</span>
          <span class="etapa-titulo">${entrega ? "Selecionar peças" : "Peças devolvidas"}</span>
          <span class="etapa-resumo" data-resumo="itens"></span>
        </header>
        <div class="etapa-corpo">
          <div class="barra-ferramentas">
            <input type="search" data-campo="filtro-item" placeholder="Filtrar peças…" />
            ${entrega ? '<button class="botao fantasma pequeno" data-acao="usar-kit">Usar kit</button>' : ""}
          </div>
          <div class="grade-itens" data-lista="itens"></div>
        </div>
      </section>

      <section class="etapa" data-etapa="3" data-estado="bloqueada">
        <header class="etapa-cabecalho">
          <span class="etapa-numero">3</span>
          <span class="etapa-titulo">Foto da bancada e conferência</span>
          <span class="etapa-resumo" data-resumo="foto"></span>
        </header>
        <div class="etapa-corpo">
          <div class="area-foto">
            <div>
              <div class="moldura-foto" data-alvo="moldura">
                <span data-alvo="dica-foto">Disponha as peças separadas na bancada padronizada</span>
                <div class="guia-bancada"></div>
              </div>
              <div class="barra-ferramentas" style="margin-top:12px">
                <button class="botao secundario" data-acao="abrir-camera">Abrir câmera</button>
                <button class="botao primario" data-acao="capturar" disabled>Fotografar</button>
                <button class="botao fantasma" data-acao="refazer" hidden>Refazer</button>
                <label class="botao fantasma" style="display:inline-grid;place-items:center">
                  Enviar arquivo
                  <input type="file" accept="image/*" capture="environment" data-campo="arquivo" hidden />
                </label>
              </div>
            </div>
            <div data-alvo="laudo"></div>
          </div>
        </div>
      </section>

      <section class="etapa" data-etapa="4" data-estado="bloqueada">
        <header class="etapa-cabecalho">
          <span class="etapa-numero">4</span>
          <span class="etapa-titulo">${entrega ? "Confirmação do recebimento" : "Registro da devolução"}</span>
        </header>
        <div class="etapa-corpo">
          <div class="escolha-confirmacao" data-alvo="confirmacao">
            <button type="button" data-confirmacao="PIN" aria-pressed="${entrega}">PIN do colaborador</button>
            <button type="button" data-confirmacao="ASSINATURA" aria-pressed="false">Assinatura</button>
            <button type="button" data-confirmacao="CRACHA" aria-pressed="false">Crachá (QR)</button>
            ${entrega ? "" : '<button type="button" data-confirmacao="SEM_CONFIRMACAO" aria-pressed="true">Sem confirmação</button>'}
          </div>

          <div data-alvo="area-pin" ${entrega ? "" : "hidden"}>
            <label style="max-width:220px">PIN
              <input type="password" inputmode="numeric" maxlength="12" data-campo="pin" placeholder="••••" />
            </label>
          </div>
          <div data-alvo="area-assinatura" hidden>
            <canvas class="tela-assinatura" data-campo="assinatura"></canvas>
            <button class="botao fantasma pequeno" data-acao="limpar-assinatura" style="margin-top:8px">Limpar</button>
          </div>
          <div data-alvo="area-cracha" hidden>
            <button class="botao secundario" data-acao="ler-cracha-confirmacao">📷 Ler crachá do colaborador</button>
            <p class="sutil" data-alvo="status-cracha"></p>
          </div>

          ${entrega ? "" : `
          <label style="max-width:260px;margin-top:12px">Destino das peças
            <select data-campo="destino">
              <option value="LAVANDERIA">Lavanderia</option>
              <option value="ESTOQUE">Direto para o estoque</option>
            </select>
          </label>`}

          <label style="margin-top:12px">Observação (opcional)
            <input type="text" data-campo="observacao" maxlength="280" placeholder="Ex.: peça com avaria no punho" />
          </label>

          <div class="linha-botoes" style="margin-top:18px">
            <button class="botao fantasma" data-acao="reiniciar">Cancelar</button>
            <button class="botao primario" data-acao="registrar">
              ${entrega ? "Registrar entrega" : "Registrar devolução"}
            </button>
          </div>
        </div>
      </section>
    </div>`;

  ligarOperacao(painel);
}

function ligarOperacao(painel) {
  const operacao = painel.dataset.operacao;
  const contexto = {
    operacao,
    colaborador: null,
    selecionados: new Map(),  // item_id -> quantidade
    foto: null,               // Blob
    fluxoCamera: null,
    confirmacao: operacao === "ENTREGA" ? "PIN" : "SEM_CONFIRMACAO",
    qrConfirmacao: "",
    assinaturaDesenhada: false,
  };
  painel._contexto = contexto;

  const etapa = (numero) => painel.querySelector(`[data-etapa="${numero}"]`);
  const definirEstado = (numero, valor) => { etapa(numero).dataset.estado = valor; };

  // ---------------------------------------------------- Etapa 1: colaborador
  const listaColaboradores = painel.querySelector('[data-lista="colaboradores"]');

  function desenharColaboradores(lista) {
    listaColaboradores.innerHTML = lista.length
      ? lista.map((c) => `
        <button class="cartao-pessoa" data-id="${c.id}"
                aria-pressed="${contexto.colaborador?.id === c.id}">
          <strong>${escapar(c.nome)}</strong>
          <span class="sutil">${escapar(c.matricula)} · ${escapar(c.setor || "sem setor")}</span>
          <span class="sutil">${escapar(c.cargo || "")}</span>
          <span class="sutil">${c.pecas_em_posse} peça(s) em posse${c.tem_pin ? "" : " · sem PIN"}</span>
        </button>`).join("")
      : '<p class="vazio">Nenhum colaborador encontrado.</p>';
  }

  async function escolherColaborador(colaborador) {
    contexto.colaborador = colaborador;
    painel.querySelector('[data-resumo="colaborador"]').textContent =
      `${colaborador.nome} · ${colaborador.matricula}`;
    definirEstado(1, "concluida");
    definirEstado(2, "ativa");
    desenharColaboradores(estado.colaboradores);

    if (operacao === "DEVOLUCAO") {
      const posse = await api(`/api/colaboradores/${colaborador.id}/posse`);
      contexto.posse = posse.pecas;
      desenharItens();
    }
    // Sem PIN cadastrado, a confirmação por PIN não é uma opção viável.
    if (operacao === "ENTREGA" && !colaborador.tem_pin) {
      selecionarConfirmacao("ASSINATURA");
      avisar("Colaborador sem PIN — use assinatura ou crachá.", "info");
    }
  }

  listaColaboradores.addEventListener("click", (evento) => {
    const cartao = evento.target.closest(".cartao-pessoa");
    if (!cartao) return;
    const colaborador = estado.colaboradores.find((c) => c.id === Number(cartao.dataset.id));
    if (colaborador) escolherColaborador(colaborador);
  });

  let temporizadorBusca;
  painel.querySelector('[data-campo="busca"]').addEventListener("input", (evento) => {
    clearTimeout(temporizadorBusca);
    temporizadorBusca = setTimeout(async () => {
      desenharColaboradores(await carregarColaboradores(evento.target.value));
    }, 220);
  });

  // ---------------------------------------------------------- Etapa 2: peças
  const listaItens = painel.querySelector('[data-lista="itens"]');

  function itensDisponiveis() {
    if (operacao === "DEVOLUCAO") {
      return (contexto.posse || []).map((p) => ({
        id: p.item_id, codigo: p.codigo, tipo: p.tipo, tamanho: p.tamanho, cor: p.cor,
        disponivel: p.quantidade, dias_em_posse: p.dias_em_posse, sla_dias: p.sla_dias,
      }));
    }
    return estado.itens;
  }

  function desenharItens() {
    const filtro = painel.querySelector('[data-campo="filtro-item"]').value.trim().toLowerCase();
    const lista = itensDisponiveis().filter((i) =>
      !filtro || `${i.codigo} ${i.tipo} ${i.tamanho} ${i.cor || ""}`.toLowerCase().includes(filtro));

    if (!lista.length) {
      listaItens.innerHTML = `<p class="vazio">${
        operacao === "DEVOLUCAO"
          ? "Este colaborador não tem peças em posse."
          : "Nenhuma peça no catálogo com esse filtro."}</p>`;
      return;
    }

    listaItens.innerHTML = lista.map((item) => {
      const quantidade = contexto.selecionados.get(item.id) || 0;
      const atrasada = operacao === "DEVOLUCAO" && item.dias_em_posse > item.sla_dias;
      const classe = item.disponivel === 0 ? "zerado" : item.disponivel <= 5 ? "baixo" : "";
      return `
        <div class="item-seletor ${quantidade ? "escolhido" : ""}" data-item="${item.id}">
          <div>
            <strong>${escapar(item.tipo)} ${escapar(item.tamanho)}</strong>
            <div class="rotulo-estoque ${classe}">
              ${escapar(item.codigo)} · ${operacao === "DEVOLUCAO"
                ? `${item.disponivel} em posse${atrasada ? ` · <span class="etiqueta critico">${item.dias_em_posse}d</span>` : ""}`
                : `${item.disponivel} disponíveis`}
            </div>
          </div>
          <div class="linha">
            <div class="contador">
              <button type="button" data-passo="-1" aria-label="Remover uma">−</button>
              <output>${quantidade}</output>
              <button type="button" data-passo="1" aria-label="Adicionar uma"
                      ${quantidade >= item.disponivel ? "disabled" : ""}>+</button>
            </div>
          </div>
        </div>`;
    }).join("");
  }

  function atualizarResumoItens() {
    const total = [...contexto.selecionados.values()].reduce((soma, q) => soma + q, 0);
    painel.querySelector('[data-resumo="itens"]').textContent = total ? `${total} peça(s)` : "";
    if (total > 0) {
      definirEstado(2, "concluida");
      definirEstado(3, "ativa");
    } else {
      definirEstado(3, "bloqueada");
      definirEstado(4, "bloqueada");
    }
  }

  listaItens.addEventListener("click", (evento) => {
    const botao = evento.target.closest("[data-passo]");
    if (!botao) return;
    const id = Number(botao.closest("[data-item]").dataset.item);
    const item = itensDisponiveis().find((i) => i.id === id);
    const atual = contexto.selecionados.get(id) || 0;
    const proximo = Math.max(0, Math.min(item.disponivel, atual + Number(botao.dataset.passo)));
    if (proximo === 0) contexto.selecionados.delete(id); else contexto.selecionados.set(id, proximo);
    desenharItens();
    atualizarResumoItens();
    limparLaudo();
  });

  painel.querySelector('[data-campo="filtro-item"]').addEventListener("input", desenharItens);

  // ----------------------------------------------------------- Etapa 3: foto
  const moldura = painel.querySelector('[data-alvo="moldura"]');
  const areaLaudo = painel.querySelector('[data-alvo="laudo"]');
  const botaoCapturar = painel.querySelector('[data-acao="capturar"]');
  const botaoRefazer = painel.querySelector('[data-acao="refazer"]');

  const limparLaudo = () => { areaLaudo.innerHTML = ""; };

  function pararCamera() {
    contexto.fluxoCamera?.getTracks().forEach((trilha) => trilha.stop());
    contexto.fluxoCamera = null;
  }

  painel.querySelector('[data-acao="abrir-camera"]').addEventListener("click", async () => {
    try {
      contexto.fluxoCamera = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 } },
      });
      const video = document.createElement("video");
      video.autoplay = true; video.playsInline = true; video.muted = true;
      video.srcObject = contexto.fluxoCamera;
      moldura.innerHTML = '<div class="guia-bancada"></div>';
      moldura.prepend(video);
      botaoCapturar.disabled = false;
    } catch {
      avisar("Câmera indisponível. Use “Enviar arquivo”.", "erro");
    }
  });

  async function definirFoto(blob) {
    pararCamera();
    contexto.foto = blob;
    const url = URL.createObjectURL(blob);
    moldura.innerHTML = `<img src="${url}" alt="Foto da bancada" />`;
    botaoCapturar.disabled = true;
    botaoRefazer.hidden = false;
    painel.querySelector('[data-resumo="foto"]').textContent = `${Math.round(blob.size / 1024)} KB`;
    definirEstado(3, "concluida");
    definirEstado(4, "ativa");
    await conferirComIa();
  }

  botaoCapturar.addEventListener("click", () => {
    const video = moldura.querySelector("video");
    if (!video) return;
    const tela = document.createElement("canvas");
    // 1600px no maior lado: nitidez suficiente para a IA sem estourar o upload em 4G.
    const escala = Math.min(1, 1600 / Math.max(video.videoWidth, video.videoHeight));
    tela.width = Math.round(video.videoWidth * escala);
    tela.height = Math.round(video.videoHeight * escala);
    tela.getContext("2d").drawImage(video, 0, 0, tela.width, tela.height);
    tela.toBlob((blob) => definirFoto(blob), "image/jpeg", 0.86);
  });

  botaoRefazer.addEventListener("click", () => {
    contexto.foto = null;
    botaoRefazer.hidden = true;
    limparLaudo();
    moldura.innerHTML = '<span>Disponha as peças separadas na bancada padronizada</span><div class="guia-bancada"></div>';
    painel.querySelector('[data-resumo="foto"]').textContent = "";
    definirEstado(3, "ativa");
    definirEstado(4, "bloqueada");
  });

  painel.querySelector('[data-campo="arquivo"]').addEventListener("change", (evento) => {
    const arquivo = evento.target.files[0];
    if (arquivo) definirFoto(arquivo);
  });

  async function conferirComIa() {
    if (!navigator.onLine) {
      areaLaudo.innerHTML = `<div class="laudo INCONCLUSIVO">
        <h4>Sem rede</h4>
        <p class="sutil">A conferência será feita quando o registro sincronizar.</p></div>`;
      return;
    }
    areaLaudo.innerHTML = '<div class="laudo INCONCLUSIVO"><h4>Conferindo…</h4></div>';

    const formulario = new FormData();
    formulario.append("itens", JSON.stringify(itensSelecionados()));
    formulario.append("foto", contexto.foto, "bancada.jpg");
    try {
      desenharLaudo(await api("/api/visao/conferir", { method: "POST", body: formulario }));
    } catch (erro) {
      areaLaudo.innerHTML = `<div class="laudo INCONCLUSIVO"><h4>Conferência indisponível</h4>
        <p class="sutil">${escapar(erro.message)}</p></div>`;
    }
  }

  function desenharLaudo(laudo) {
    const titulos = {
      CONFERE: "Confere com o declarado",
      DIVERGENTE: "Divergência encontrada",
      INCONCLUSIVO: "Não foi possível concluir",
    };
    areaLaudo.innerHTML = `
      <div class="laudo ${laudo.status}">
        <h4>${titulos[laudo.status]}</h4>
        <div class="contagem">${laudo.total_detectado ?? "—"} / ${laudo.total_declarado}</div>
        <span class="sutil">contadas na foto / declaradas${
          laudo.confianca ? ` · confiança ${Math.round(laudo.confianca * 100)}%` : ""}</span>
        ${laudo.itens_detectados?.length ? `<ul>${laudo.itens_detectados
          .map((i) => `<li>${i.quantidade}× ${escapar(i.tipo)}</li>`).join("")}</ul>` : ""}
        ${laudo.divergencias?.length ? `<ul>${laudo.divergencias
          .map((d) => `<li>${escapar(d)}</li>`).join("")}</ul>` : ""}
        ${laudo.observacoes ? `<p class="sutil">${escapar(laudo.observacoes)}</p>` : ""}
        <span class="sutil">provedor: ${escapar(laudo.provedor)}</span>
      </div>`;
  }

  // --------------------------------------------------- Etapa 4: confirmação
  function selecionarConfirmacao(modo) {
    contexto.confirmacao = modo;
    $$("[data-confirmacao]", painel).forEach((botao) => {
      botao.setAttribute("aria-pressed", String(botao.dataset.confirmacao === modo));
    });
    painel.querySelector('[data-alvo="area-pin"]').hidden = modo !== "PIN";
    painel.querySelector('[data-alvo="area-assinatura"]').hidden = modo !== "ASSINATURA";
    painel.querySelector('[data-alvo="area-cracha"]').hidden = modo !== "CRACHA";
  }

  painel.querySelector('[data-alvo="confirmacao"]').addEventListener("click", (evento) => {
    const botao = evento.target.closest("[data-confirmacao]");
    if (botao) selecionarConfirmacao(botao.dataset.confirmacao);
  });

  // Assinatura em canvas — funciona com dedo, caneta e mouse.
  const tela = painel.querySelector('[data-campo="assinatura"]');
  const pincel = tela.getContext("2d");
  let desenhando = false;

  function ajustarTela() {
    const proporcao = window.devicePixelRatio || 1;
    const caixa = tela.getBoundingClientRect();
    if (!caixa.width) return;
    tela.width = caixa.width * proporcao;
    tela.height = caixa.height * proporcao;
    pincel.scale(proporcao, proporcao);
    pincel.lineWidth = 2.4;
    pincel.lineCap = "round";
    pincel.lineJoin = "round";
    pincel.strokeStyle = "#10212b";
  }
  new ResizeObserver(ajustarTela).observe(tela);

  const posicao = (evento) => {
    const caixa = tela.getBoundingClientRect();
    return [evento.clientX - caixa.left, evento.clientY - caixa.top];
  };

  tela.addEventListener("pointerdown", (evento) => {
    desenhando = true;
    contexto.assinaturaDesenhada = true;
    tela.setPointerCapture(evento.pointerId);
    pincel.beginPath();
    pincel.moveTo(...posicao(evento));
  });
  tela.addEventListener("pointermove", (evento) => {
    if (!desenhando) return;
    pincel.lineTo(...posicao(evento));
    pincel.stroke();
  });
  tela.addEventListener("pointerup", () => { desenhando = false; });

  painel.querySelector('[data-acao="limpar-assinatura"]').addEventListener("click", () => {
    pincel.clearRect(0, 0, tela.width, tela.height);
    contexto.assinaturaDesenhada = false;
  });

  // Leitura de QR pela câmera (BarcodeDetector) com digitação como alternativa.
  async function lerQr(aoLer) {
    if (!("BarcodeDetector" in window)) {
      const conteudo = prompt("Leitor de QR indisponível neste navegador.\nCole o conteúdo do QR Code:");
      if (conteudo) aoLer(conteudo);
      return;
    }
    let fluxo;
    try {
      fluxo = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } } });
    } catch {
      avisar("Câmera indisponível para leitura.", "erro");
      return;
    }

    const detector = new window.BarcodeDetector({ formats: ["qr_code"] });
    const video = document.createElement("video");
    video.autoplay = true; video.playsInline = true; video.muted = true; video.srcObject = fluxo;
    video.style.width = "100%"; video.style.borderRadius = "12px";

    abrirModal(`<h3>Aponte para o QR Code</h3><div id="area-leitor"></div>
      <div class="linha-botoes"><button class="botao fantasma" data-fechar>Cancelar</button></div>`);
    $("#area-leitor").append(video);

    const encerrar = () => { clearInterval(laco); fluxo.getTracks().forEach((t) => t.stop()); fecharModal(); };
    $("#modal").addEventListener("click", (e) => { if (e.target.dataset.fechar !== undefined) encerrar(); });

    const laco = setInterval(async () => {
      try {
        const [codigo] = await detector.detect(video);
        if (codigo) { encerrar(); aoLer(codigo.rawValue); }
      } catch { /* quadro sem código */ }
    }, 320);
  }

  painel.querySelector('[data-acao="ler-cracha"]').addEventListener("click", () => {
    lerQr(async (conteudo) => {
      try {
        const { escopo, registro } = await api("/api/qr/resolver", { json: { conteudo } });
        if (escopo !== "colaborador") { avisar("Este QR não é um crachá.", "erro"); return; }
        estado.colaboradores = [registro, ...estado.colaboradores.filter((c) => c.id !== registro.id)];
        await escolherColaborador({ ...registro, pecas_em_posse: registro.pecas_em_posse ?? 0, tem_pin: true });
        contexto.qrConfirmacao = registro.qr_token;
      } catch (erro) { avisar(erro.message, "erro"); }
    });
  });

  painel.querySelector('[data-acao="ler-cracha-confirmacao"]').addEventListener("click", () => {
    lerQr(async (conteudo) => {
      try {
        const { escopo, registro } = await api("/api/qr/resolver", { json: { conteudo } });
        const estaCerto = escopo === "colaborador" && registro.id === contexto.colaborador?.id;
        contexto.qrConfirmacao = estaCerto ? registro.qr_token : "";
        painel.querySelector('[data-alvo="status-cracha"]').textContent = estaCerto
          ? `✓ Crachá de ${registro.nome} confirmado`
          : "✗ Crachá não corresponde ao colaborador selecionado";
      } catch (erro) { avisar(erro.message, "erro"); }
    });
  });

  const kit = painel.querySelector('[data-acao="usar-kit"]');
  kit?.addEventListener("click", async () => {
    const kits = await api("/api/qr/kits");
    if (!kits.length) { avisar("Nenhum kit cadastrado.", "info"); return; }
    abrirModal(`<h3>Kits</h3>${kits.map((k) => `
      <button class="cartao-pessoa" data-kit="${k.id}" style="width:100%;margin-bottom:8px">
        <strong>${escapar(k.nome)}</strong>
        <span class="sutil">${k.itens.map((i) => `${i.quantidade}× ${escapar(i.tipo)} ${escapar(i.tamanho)}`).join(", ")}</span>
      </button>`).join("")}
      <div class="linha-botoes"><button class="botao fantasma" data-fechar>Fechar</button></div>`);

    $("#modal").addEventListener("click", (evento) => {
      const escolhido = evento.target.closest("[data-kit]");
      if (!escolhido) return;
      const selecionado = kits.find((k) => k.id === Number(escolhido.dataset.kit));
      selecionado.itens.forEach((i) => {
        contexto.selecionados.set(i.item_id, (contexto.selecionados.get(i.item_id) || 0) + i.quantidade);
      });
      fecharModal();
      desenharItens();
      atualizarResumoItens();
    }, { once: true });
  });

  // ------------------------------------------------------------- Gravação
  const itensSelecionados = () =>
    [...contexto.selecionados.entries()].map(([item_id, quantidade]) => ({ item_id, quantidade }));

  painel.querySelector('[data-acao="registrar"]').addEventListener("click", async (evento) => {
    const botao = evento.currentTarget;
    if (!contexto.colaborador) return avisar("Selecione o colaborador.", "erro");
    if (!contexto.selecionados.size) return avisar("Selecione ao menos uma peça.", "erro");
    if (!contexto.foto) return avisar("A foto da bancada é obrigatória.", "erro");

    const campos = {
      colaborador_id: contexto.colaborador.id,
      itens: JSON.stringify(itensSelecionados()),
      confirmacao: contexto.confirmacao,
      observacao: painel.querySelector('[data-campo="observacao"]').value,
      chave_idempotencia: `${operacao}-${contexto.colaborador.id}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    };
    if (operacao === "DEVOLUCAO") campos.destino = painel.querySelector('[data-campo="destino"]').value;

    let assinatura = null;
    if (contexto.confirmacao === "PIN") {
      campos.pin = painel.querySelector('[data-campo="pin"]').value;
      if (!campos.pin) return avisar("Informe o PIN do colaborador.", "erro");
    } else if (contexto.confirmacao === "CRACHA") {
      if (!contexto.qrConfirmacao) return avisar("Leia o crachá do colaborador.", "erro");
      campos.qr_confirmacao = contexto.qrConfirmacao;
    } else if (contexto.confirmacao === "ASSINATURA") {
      if (!contexto.assinaturaDesenhada) return avisar("Capture a assinatura.", "erro");
      assinatura = await new Promise((resolver) => tela.toBlob(resolver, "image/png"));
    }

    const rota = operacao === "ENTREGA" ? "/api/movimentacoes/entrega" : "/api/movimentacoes/devolucao";
    botao.disabled = true;

    // Sem rede: guarda localmente e sincroniza depois — a rouparia não pode parar.
    if (!navigator.onLine) {
      await enfileirar({ chave: campos.chave_idempotencia, rota, campos, foto: contexto.foto, assinatura });
      atualizarSeloFila();
      avisar("Sem rede: registro guardado e será enviado ao reconectar.", "info", 6000);
      botao.disabled = false;
      reiniciar();
      return;
    }

    const formulario = new FormData();
    Object.entries(campos).forEach(([chave, valor]) => {
      if (valor !== null && valor !== undefined && valor !== "") formulario.append(chave, valor);
    });
    formulario.append("foto", contexto.foto, "bancada.jpg");
    if (assinatura) formulario.append("assinatura", assinatura, "assinatura.png");

    try {
      const resultado = await api(rota, { method: "POST", body: formulario });
      avisar(
        `${operacao === "ENTREGA" ? "Entrega" : "Devolução"} #${resultado.movimentacao.id} registrada ` +
        `(conferência: ${resultado.conferencia.status.toLowerCase()}).`, "ok", 6000);
      await carregarItens();
      reiniciar();
    } catch (erro) {
      avisar(erro.message, "erro", 9000);
    } finally {
      botao.disabled = false;
    }
  });

  function reiniciar() {
    pararCamera();
    montarOperacao(painel);
  }
  painel.querySelector('[data-acao="reiniciar"]').addEventListener("click", reiniciar);

  desenharColaboradores(estado.colaboradores);
  desenharItens();
  selecionarConfirmacao(contexto.confirmacao);
}

// ==========================================================================
// Colaboradores
// ==========================================================================
async function desenharPainelColaboradores() {
  const lista = await carregarColaboradores($("#busca-colaborador").value);
  $("#lista-colaboradores").innerHTML = lista.length
    ? lista.map((c) => `
      <button class="cartao-pessoa" data-id="${c.id}">
        <strong>${escapar(c.nome)}</strong>
        <span class="sutil">${escapar(c.matricula)} · ${escapar(c.setor || "sem setor")}</span>
        <span class="sutil">${escapar(c.cargo || "")}</span>
        <span class="sutil">${c.pecas_em_posse} peça(s) em posse</span>
      </button>`).join("")
    : '<p class="vazio">Nenhum colaborador encontrado.</p>';
  $("#detalhe-colaborador").innerHTML = "";
}

async function abrirDetalheColaborador(id) {
  const dados = await api(`/api/colaboradores/${id}/posse`);
  const { colaborador, pecas, historico } = dados;

  $("#detalhe-colaborador").innerHTML = `
    <article class="cartao">
      <header class="cartao-cabecalho">
        <div>
          <h3>${escapar(colaborador.nome)}</h3>
          <span class="sutil">${escapar(colaborador.matricula)} · ${escapar(colaborador.setor || "sem setor")} · ${escapar(colaborador.cargo || "")}</span>
        </div>
        <div>
          <button class="botao secundario pequeno" data-cracha="${id}">Crachá QR</button>
          ${podeGerir() ? `<button class="botao fantasma pequeno" data-pin="${id}">Redefinir PIN</button>` : ""}
        </div>
      </header>
      <h4 style="font-size:.9rem;margin-bottom:8px">Peças em posse</h4>
      <div class="rolagem">${pecas.length ? `
        <table><thead><tr>
          <th>Peça</th><th>Código</th><th class="numero">Qtd.</th><th>Entregue</th><th class="numero">Dias</th><th>SLA</th>
        </tr></thead><tbody>${pecas.map((p) => `
          <tr>
            <td>${escapar(p.tipo)} ${escapar(p.tamanho)}</td>
            <td><code>${escapar(p.codigo)}</code></td>
            <td class="numero">${p.quantidade}</td>
            <td>${dataHora(p.entregue_em)}</td>
            <td class="numero">${p.dias_em_posse ?? "—"}</td>
            <td>${p.dias_em_posse > p.sla_dias
              ? `<span class="etiqueta critico">vencido (${p.sla_dias}d)</span>`
              : `<span class="sutil">${p.sla_dias}d</span>`}</td>
          </tr>`).join("")}</tbody></table>`
        : '<p class="vazio">Sem peças em posse.</p>'}</div>

      <h4 style="font-size:.9rem;margin:18px 0 8px">Histórico</h4>
      <div class="rolagem">${historico.length ? `
        <table><thead><tr>
          <th>#</th><th>Tipo</th><th>Data</th><th class="numero">Peças</th><th>Conferência</th><th>Confirmação</th>
        </tr></thead><tbody>${historico.map((m) => `
          <tr>
            <td>${m.id}</td><td>${escapar(m.tipo)}</td><td>${dataHora(m.criado_em)}</td>
            <td class="numero">${m.total_pecas ?? 0}</td>
            <td>${m.ia_status ? `<span class="etiqueta ${m.ia_status}">${m.ia_status.toLowerCase()}</span>` : "—"}</td>
            <td class="sutil">${escapar(m.confirmacao)}</td>
          </tr>`).join("")}</tbody></table>`
        : '<p class="vazio">Sem movimentações.</p>'}</div>
    </article>`;

  $("#detalhe-colaborador").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

// ==========================================================================
// Estoque
// ==========================================================================
async function desenharEstoque() {
  await carregarItens();
  const filtro = $("#busca-item").value.trim().toLowerCase();
  const lista = estado.itens.filter((i) =>
    !filtro || `${i.codigo} ${i.tipo} ${i.tamanho} ${i.cor}`.toLowerCase().includes(filtro));

  $("#tabela-estoque").innerHTML = `
    <div class="cartao"><div class="rolagem">
      <table><thead><tr>
        <th>Código</th><th>Peça</th><th>Tam.</th><th>Cor</th>
        <th class="numero">Disponível</th><th class="numero">Em uso</th>
        <th class="numero">Lavanderia</th><th class="numero">Mínimo</th>
        <th class="numero">Valor</th><th>SLA</th>${podeGerir() ? "<th></th>" : ""}
      </tr></thead><tbody>${lista.map((i) => `
        <tr>
          <td><code>${escapar(i.codigo)}</code></td>
          <td>${escapar(i.tipo)}</td>
          <td>${escapar(i.tamanho)}</td>
          <td class="sutil">${escapar(i.cor)}</td>
          <td class="numero ${i.abaixo_do_minimo ? "" : ""}">${
            i.abaixo_do_minimo ? `<span class="etiqueta atencao">${i.disponivel}</span>` : i.disponivel}</td>
          <td class="numero">${i.em_uso}</td>
          <td class="numero">${i.em_lavanderia}</td>
          <td class="numero sutil">${i.minimo}</td>
          <td class="numero">${dinheiro(i.valor_unitario)}</td>
          <td class="sutil">${i.sla_dias}d</td>
          ${podeGerir() ? `<td><button class="botao fantasma pequeno" data-repor="${i.id}">Repor</button></td>` : ""}
        </tr>`).join("")}</tbody></table>
    </div></div>`;
}

function abrirReposicao(itemId) {
  const item = estado.itens.find((i) => i.id === itemId);
  abrirModal(`
    <h3>Repor ${escapar(item.tipo)} ${escapar(item.tamanho)}</h3>
    <p class="sutil">${escapar(item.codigo)} · ${item.disponivel} disponíveis · ${item.em_lavanderia} na lavanderia</p>
    <form id="form-reposicao">
      <label>Quantidade<input name="quantidade" type="number" min="1" value="10" required /></label>
      <label>Origem
        <select name="origem">
          <option value="COMPRA">Compra / peça nova</option>
          <option value="LAVANDERIA">Retorno da lavanderia</option>
        </select>
      </label>
      <label>Observação<input name="observacao" maxlength="280" /></label>
      <div class="linha-botoes">
        <button type="button" class="botao fantasma" data-fechar>Cancelar</button>
        <button type="submit" class="botao primario">Registrar entrada</button>
      </div>
    </form>`);

  $("#form-reposicao").addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const dados = new FormData(evento.target);
    try {
      await api("/api/estoque/reposicao", {
        json: {
          item_id: itemId,
          quantidade: Number(dados.get("quantidade")),
          origem: dados.get("origem"),
          observacao: dados.get("observacao") || null,
        },
      });
      fecharModal();
      avisar("Estoque atualizado.", "ok");
      desenharEstoque();
    } catch (erro) { avisar(erro.message, "erro"); }
  });
}

// ==========================================================================
// Painel de indicadores
// ==========================================================================
function barras(linhas, campo = "pecas") {
  if (!linhas.length) return '<p class="vazio">Sem dados no período.</p>';
  const maximo = Math.max(...linhas.map((l) => l[campo] || 0)) || 1;
  return linhas.map((linha) => `
    <div class="barra-linha">
      <span title="${escapar(linha.rotulo)}" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escapar(linha.rotulo)}</span>
      <div class="barra-trilho"><div class="barra-preenchida" style="width:${((linha[campo] / maximo) * 100).toFixed(1)}%"></div></div>
      <span class="barra-valor">${linha[campo]}</span>
    </div>`).join("");
}

function serieDiaria(serie) {
  if (!serie.length) return '<p class="vazio">Sem entregas no período.</p>';
  const largura = 100, altura = 40;
  const maximo = Math.max(...serie.map((p) => p.pecas)) || 1;
  const pontos = serie.map((ponto, indice) => {
    const x = serie.length === 1 ? largura / 2 : (indice / (serie.length - 1)) * largura;
    return `${x.toFixed(2)},${(altura - (ponto.pecas / maximo) * altura).toFixed(2)}`;
  }).join(" ");

  return `
    <svg viewBox="0 0 ${largura} ${altura}" preserveAspectRatio="none"
         style="width:100%;height:170px;overflow:visible" role="img"
         aria-label="Peças entregues por dia">
      <polyline points="${pontos}" fill="none" stroke="var(--teal-500)" stroke-width="1.1"
                vector-effect="non-scaling-stroke" stroke-linejoin="round" />
      <polygon points="0,${altura} ${pontos} ${largura},${altura}" fill="var(--teal-500)" opacity=".13" />
    </svg>
    <div class="sutil" style="display:flex;justify-content:space-between">
      <span>${serie[0].dia}</span><span>pico: ${maximo} peças</span><span>${serie.at(-1).dia}</span>
    </div>`;
}

async function desenharIndicadores() {
  const resumo = await api("/api/dashboard/resumo");
  const entregas = resumo.movimentos_30d.ENTREGA || { movimentos: 0, pecas: 0 };
  const devolucoes = resumo.movimentos_30d.DEVOLUCAO || { movimentos: 0, pecas: 0 };
  const taxaRetorno = entregas.pecas ? Math.round((devolucoes.pecas / entregas.pecas) * 100) : 0;
  const conferidas = resumo.qualidade_ia_30d.CONFERE || 0;
  const analisadas = Object.entries(resumo.qualidade_ia_30d)
    .filter(([chave]) => chave !== "SEM_ANALISE")
    .reduce((soma, [, valor]) => soma + valor, 0);

  $("#cartoes-resumo").innerHTML = `
    <div class="metrica"><div class="valor">${resumo.estoque.disponivel}</div><div class="rotulo">Disponível</div></div>
    <div class="metrica"><div class="valor">${resumo.estoque.em_uso}</div><div class="rotulo">Em uso</div></div>
    <div class="metrica"><div class="valor">${resumo.estoque.em_lavanderia}</div><div class="rotulo">Lavanderia</div></div>
    <div class="metrica"><div class="valor">${entregas.pecas}</div><div class="rotulo">Entregues (30d)</div></div>
    <div class="metrica"><div class="valor">${taxaRetorno}%</div><div class="rotulo">Taxa de retorno</div></div>
    <div class="metrica ${resumo.alertas.criticos ? "destaque-erro" : ""}">
      <div class="valor">${resumo.alertas.total}</div><div class="rotulo">Alertas de atraso</div></div>
    <div class="metrica ${resumo.alertas.valor_exposto > 0 ? "destaque-alerta" : ""}">
      <div class="valor" style="font-size:1.3rem">${dinheiro(resumo.alertas.valor_exposto)}</div>
      <div class="rotulo">Valor exposto</div></div>
    <div class="metrica"><div class="valor">${analisadas ? Math.round((conferidas / analisadas) * 100) : 0}%</div>
      <div class="rotulo">Conferência OK (IA)</div></div>`;

  await desenharConsumo();

  const alertas = await api("/api/alertas");
  $("#resumo-alertas").textContent = `${alertas.total} pendência(s) · ${dinheiro(alertas.valor_exposto)} expostos`;
  $("#lista-alertas").innerHTML = alertas.alertas.length ? `
    <div class="rolagem"><table><thead><tr>
      <th>Colaborador</th><th>Setor</th><th>Peça</th><th class="numero">Qtd.</th>
      <th class="numero">Dias de atraso</th><th class="numero">Valor</th><th>Severidade</th>
    </tr></thead><tbody>${alertas.alertas.map((a) => `
      <tr>
        <td>${escapar(a.colaborador)}<div class="sutil">${escapar(a.matricula)}</div></td>
        <td class="sutil">${escapar(a.setor || "—")}</td>
        <td>${escapar(a.tipo)} ${escapar(a.tamanho)}<div class="sutil"><code>${escapar(a.codigo)}</code></div></td>
        <td class="numero">${a.quantidade}</td>
        <td class="numero">${a.dias_atraso}</td>
        <td class="numero">${dinheiro(a.valor_exposto)}</td>
        <td><span class="etiqueta ${a.severidade}">${a.severidade}</span></td>
      </tr>`).join("")}</tbody></table></div>`
    : '<p class="vazio">Nenhuma peça vencida. 🎉</p>';
}

async function desenharConsumo() {
  const agrupar = $("#agrupamento-consumo").value;
  const consumo = await api(`/api/dashboard/consumo?agrupar=${agrupar}`);
  $("#grafico-consumo").innerHTML = barras(consumo.linhas);
  $("#grafico-serie").innerHTML = serieDiaria(consumo.serie_diaria);
}

// ==========================================================================
// Auditoria
// ==========================================================================
async function desenharMovimentacoes() {
  const tipo = $("#filtro-movimentacao").value;
  const dados = await api(`/api/movimentacoes?limite=60${tipo ? `&tipo=${tipo}` : ""}`);

  $("#lista-movimentacoes").innerHTML = dados.registros.length ? `
    <div class="rolagem"><table><thead><tr>
      <th>#</th><th>Tipo</th><th>Data</th><th>Colaborador</th><th>Setor</th>
      <th class="numero">Peças</th><th>Conferência</th><th>Confirmação</th><th>Evidência</th>
    </tr></thead><tbody>${dados.registros.map((m) => `
      <tr>
        <td>${m.id}</td>
        <td>${escapar(m.tipo)}${m.destino ? `<div class="sutil">${escapar(m.destino)}</div>` : ""}</td>
        <td>${dataHora(m.criado_em)}</td>
        <td>${escapar(m.colaborador || "—")}<div class="sutil">${escapar(m.matricula || "")}</div></td>
        <td class="sutil">${escapar(m.setor || "—")}</td>
        <td class="numero">${m.total_pecas ?? 0}</td>
        <td>${m.ia_status ? `<span class="etiqueta ${m.ia_status}">${m.ia_status.toLowerCase()}</span>` : "—"}</td>
        <td class="sutil">${escapar(m.confirmacao)}</td>
        <td>${m.foto_nome
          ? `<a href="/api/fotos/${encodeURIComponent(m.foto_nome)}?t=${encodeURIComponent(estado.token)}" target="_blank" rel="noopener">ver foto</a>`
          : '<span class="sutil">—</span>'}</td>
      </tr>`).join("")}</tbody></table></div>
    <p class="sutil" style="margin-top:10px">${dados.registros.length} de ${dados.total} movimentações.</p>`
    : '<p class="vazio">Nenhuma movimentação registrada.</p>';
}

async function verificarCadeia() {
  const alvo = $("#resultado-auditoria");
  alvo.innerHTML = "Recalculando a cadeia…";
  try {
    const resultado = await api("/api/auditoria/verificar");
    alvo.innerHTML = resultado.integra
      ? `<div class="laudo CONFERE">
           <h4>Cadeia íntegra</h4>
           <p>${resultado.total_verificado} movimentações verificadas. Nenhum registro foi alterado.</p>
           <span class="sutil">Hash final: <code>${escapar(resultado.hash_final.slice(0, 32))}…</code></span>
         </div>`
      : `<div class="laudo DIVERGENTE">
           <h4>Cadeia quebrada</h4>
           <p>Divergência a partir da movimentação #${resultado.quebra_em}.</p>
           <span class="sutil">esperado <code>${escapar(resultado.hash_esperado.slice(0, 24))}…</code> ·
           registrado <code>${escapar(resultado.hash_registrado.slice(0, 24))}…</code></span>
         </div>`;
  } catch (erro) {
    alvo.innerHTML = `<p class="erro">${escapar(erro.message)}</p>`;
  }
}

// ==========================================================================
// Modal e navegação
// ==========================================================================
function abrirModal(html) {
  $(".modal-conteudo").innerHTML = html;
  $("#modal").hidden = false;
}
function fecharModal() { $("#modal").hidden = true; }

$("#modal").addEventListener("click", (evento) => {
  if (evento.target.id === "modal" || evento.target.dataset.fechar !== undefined) fecharModal();
});
document.addEventListener("keydown", (evento) => { if (evento.key === "Escape") fecharModal(); });

const carregadoresDePainel = {
  colaboradores: desenharPainelColaboradores,
  estoque: desenharEstoque,
  indicadores: desenharIndicadores,
  auditoria: desenharMovimentacoes,
};

$$(".aba").forEach((aba) => {
  aba.addEventListener("click", async () => {
    $$(".aba").forEach((outra) => outra.classList.toggle("ativa", outra === aba));
    $$(".painel").forEach((painel) =>
      painel.classList.toggle("ativo", painel.id === `painel-${aba.dataset.painel}`));
    try {
      await carregadoresDePainel[aba.dataset.painel]?.();
    } catch (erro) { avisar(erro.message, "erro"); }
  });
});

// ------------------------------------------------------------- Formulários
function abrirNovoColaborador() {
  abrirModal(`
    <h3>Novo colaborador</h3>
    <form id="form-colaborador">
      <div class="duas-colunas">
        <label>Matrícula<input name="matricula" required maxlength="40" /></label>
        <label>Cargo<input name="cargo" maxlength="80" /></label>
      </div>
      <label>Nome<input name="nome" required maxlength="140" /></label>
      <div class="duas-colunas">
        <label>Setor
          <select name="setor_id">
            <option value="">—</option>
            ${estado.setores.map((s) => `<option value="${s.id}">${escapar(s.nome)}</option>`).join("")}
          </select>
        </label>
        <label>PIN inicial<input name="pin" inputmode="numeric" minlength="4" maxlength="12" /></label>
      </div>
      <div class="linha-botoes">
        <button type="button" class="botao fantasma" data-fechar>Cancelar</button>
        <button type="submit" class="botao primario">Cadastrar</button>
      </div>
    </form>`);

  $("#form-colaborador").addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const dados = Object.fromEntries(new FormData(evento.target));
    try {
      await api("/api/colaboradores", {
        json: {
          matricula: dados.matricula,
          nome: dados.nome,
          cargo: dados.cargo || null,
          setor_id: dados.setor_id ? Number(dados.setor_id) : null,
          pin: dados.pin || null,
        },
      });
      fecharModal();
      avisar("Colaborador cadastrado.", "ok");
      desenharPainelColaboradores();
    } catch (erro) { avisar(erro.message, "erro"); }
  });
}

function abrirNovoItem() {
  abrirModal(`
    <h3>Nova peça no catálogo</h3>
    <form id="form-item">
      <div class="duas-colunas">
        <label>Código<input name="codigo" required maxlength="40" placeholder="JAL-BR-M" /></label>
        <label>Tipo<input name="tipo" required maxlength="60" placeholder="jaleco" /></label>
      </div>
      <div class="duas-colunas">
        <label>Tamanho<input name="tamanho" required maxlength="12" placeholder="M" /></label>
        <label>Cor<input name="cor" maxlength="30" value="branco" /></label>
      </div>
      <div class="duas-colunas">
        <label>Valor unitário (R$)<input name="valor_unitario" type="number" step="0.01" min="0" value="0" /></label>
        <label>SLA de devolução (dias)<input name="sla_dias" type="number" min="1" value="30" /></label>
      </div>
      <div class="duas-colunas">
        <label>Estoque inicial<input name="estoque_inicial" type="number" min="0" value="0" /></label>
        <label>Estoque mínimo<input name="minimo" type="number" min="0" value="0" /></label>
      </div>
      <div class="linha-botoes">
        <button type="button" class="botao fantasma" data-fechar>Cancelar</button>
        <button type="submit" class="botao primario">Cadastrar</button>
      </div>
    </form>`);

  $("#form-item").addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const dados = Object.fromEntries(new FormData(evento.target));
    try {
      await api("/api/itens", {
        json: {
          codigo: dados.codigo,
          tipo: dados.tipo,
          tamanho: dados.tamanho,
          cor: dados.cor || "branco",
          valor_unitario: Number(dados.valor_unitario),
          sla_dias: Number(dados.sla_dias),
          estoque_inicial: Number(dados.estoque_inicial),
          minimo: Number(dados.minimo),
        },
      });
      fecharModal();
      avisar("Peça cadastrada.", "ok");
      desenharEstoque();
    } catch (erro) { avisar(erro.message, "erro"); }
  });
}

function abrirRedefinirPin(id) {
  abrirModal(`
    <h3>Redefinir PIN</h3>
    <form id="form-pin">
      <label>Novo PIN (somente números)
        <input name="pin" inputmode="numeric" pattern="\\d{4,12}" minlength="4" maxlength="12" required />
      </label>
      <div class="linha-botoes">
        <button type="button" class="botao fantasma" data-fechar>Cancelar</button>
        <button type="submit" class="botao primario">Salvar</button>
      </div>
    </form>`);

  $("#form-pin").addEventListener("submit", async (evento) => {
    evento.preventDefault();
    try {
      await api(`/api/colaboradores/${id}/pin`, {
        method: "PUT",
        json: { pin: new FormData(evento.target).get("pin") },
      });
      fecharModal();
      avisar("PIN atualizado.", "ok");
    } catch (erro) { avisar(erro.message, "erro"); }
  });
}

// ------------------------------------------------------- Ligações da página
$("#form-login").addEventListener("submit", entrar);
$("#botao-sair").addEventListener("click", async () => {
  await api("/api/auth/logout", { method: "POST" }).catch(() => {});
  encerrarSessao();
});

$("#busca-colaborador").addEventListener("input", () => {
  clearTimeout(window._buscaColaborador);
  window._buscaColaborador = setTimeout(desenharPainelColaboradores, 240);
});
$("#btn-novo-colaborador").addEventListener("click", abrirNovoColaborador);
$("#lista-colaboradores").addEventListener("click", (evento) => {
  const cartao = evento.target.closest(".cartao-pessoa");
  if (cartao) abrirDetalheColaborador(Number(cartao.dataset.id));
});
$("#detalhe-colaborador").addEventListener("click", (evento) => {
  const cracha = evento.target.closest("[data-cracha]");
  if (cracha) {
    abrirModal(`<h3>Crachá QR</h3>
      <img src="/api/qr/colaborador/${cracha.dataset.cracha}.svg?t=${encodeURIComponent(estado.token)}" alt="QR Code do crachá"
           style="width:min(280px,100%);display:block;margin:12px auto;background:#fff;border-radius:12px;padding:12px" />
      <p class="sutil" style="text-align:center">Imprima e cole no crachá. O código não contém dados pessoais.</p>
      <div class="linha-botoes">
        <button class="botao secundario" onclick="window.print()">Imprimir</button>
        <button class="botao fantasma" data-fechar>Fechar</button>
      </div>`);
  }
  const pin = evento.target.closest("[data-pin]");
  if (pin) abrirRedefinirPin(Number(pin.dataset.pin));
});

$("#busca-item").addEventListener("input", () => {
  clearTimeout(window._buscaItem);
  window._buscaItem = setTimeout(desenharEstoque, 240);
});
$("#btn-novo-item").addEventListener("click", abrirNovoItem);
$("#tabela-estoque").addEventListener("click", (evento) => {
  const repor = evento.target.closest("[data-repor]");
  if (repor) abrirReposicao(Number(repor.dataset.repor));
});

$("#agrupamento-consumo").addEventListener("change", desenharConsumo);
$("#filtro-movimentacao").addEventListener("change", desenharMovimentacoes);
$("#btn-verificar").addEventListener("click", verificarCadeia);
$("#btn-exportar").addEventListener("click", async () => {
  try {
    const resposta = await api("/api/auditoria/exportar.csv");
    const url = URL.createObjectURL(await resposta.blob());
    Object.assign(document.createElement("a"), { href: url, download: "auditoria-uniformes.csv" }).click();
    URL.revokeObjectURL(url);
  } catch (erro) { avisar(erro.message, "erro"); }
});

// --------------------------------------------------------- Estado da rede
function atualizarSeloConexao() {
  const selo = $("#selo-conexao");
  const online = navigator.onLine;
  selo.textContent = online ? "on-line" : "off-line";
  selo.className = `selo ${online ? "online" : "offline"}`;
  if (online) escoarFila();
}
window.addEventListener("online", atualizarSeloConexao);
window.addEventListener("offline", atualizarSeloConexao);

// ------------------------------------------------------------- Inicialização
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

atualizarSeloConexao();
atualizarSeloFila();

if (estado.token) {
  iniciarAplicacao().catch(() => encerrarSessao());
} else {
  $("#tela-login").hidden = false;
}
