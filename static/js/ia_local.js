function assistenteLocal(){
  const q = (document.getElementById('pergunta').value || '').toLowerCase();
  const ctx = (document.getElementById('contexto').value || '').toLowerCase();
  let r = [];

  // Regras simples por palavras-chave (pode evoluir)
  if(q.includes('distribuir') || q.includes('faturamento') || q.includes('alocar')){
    r.push('Sugestão de alocação: 50% operação (boletos/insumos), 30% salários/comissões, 10% impostos, 10% reserva/caixa.');
    r.push('Ajuste conforme sazonalidade e compromissos fixos da semana.');
  }
  if(q.includes('estoque') || ctx.includes('estoque')){
    r.push('Faça reposição por criticidade (ABC): A = itens que param serviço (pó, oxidante), B = uso frequente (luvas, touca), C = comodities (café, papel). Reponha A imediatamente.');
  }
  if(q.includes('preço') || q.includes('precificar')){
    r.push('Inclua taxa do cartão + comissão + margem alvo. Use a calculadora ao lado para simular o preço mínimo.');
  }
  if(q.includes('comissão') || ctx.includes('comissão')){
    r.push('Padrão 40% funciona bem para cor e tratamento. Para corte simples, avalie 30–35% dependendo de ticket e volume.');
  }
  if(q.includes('meta') || q.includes('venda') || q.includes('clientes')){
    r.push('Metas diárias: defina ticket médio e número de atendimentos alvo. Promova “combo retorno da 1ª lavada” para elevar LTV.');
  }

  if(r.length===0){
    r.push('Ainda não reconheci o tema. Tente ser mais específico: ex. “como distribuir faturamento de hoje?” ou “como precificar mechas 2x?”');
  }

  document.getElementById('resp-ia').innerHTML = r.map(x=>`• ${x}`).join('<br/>');
}