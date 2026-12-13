// Search and discipline filter of the reference library.
// Kept in its own file because the server's Content-Security-Policy blocks inline scripts.
const $=id=>document.getElementById(id);
let cards=[...document.querySelectorAll('#cards article')];
function filter(){
 const term=$('q').value.trim().toLocaleLowerCase('pt-BR'),discipline=$('d').value;
 for(const card of cards)card.hidden=Boolean(discipline&&card.dataset.disc!==discipline)||!card.dataset.search.includes(term);
 const shown=cards.filter(card=>!card.hidden).length;
 $('counter').textContent=`${shown} ${shown===1?'referência':'referências'}`;
}
// Only the disciplines in use appear, the same ones the server lists in the catalog.
async function start(){
 const catalog=await fetch('/api/v1/catalog').then(response=>response.ok?response.json():Promise.reject(Error(response.status)));
 const names=[...new Set(catalog.map(item=>item.discipline))];
 for(const card of cards)if(!names.includes(card.dataset.disc))card.remove();
 cards=cards.filter(card=>card.isConnected);
 $('d').append(...names.filter(name=>cards.some(card=>card.dataset.disc===name)).map(name=>new Option(name)));
 $('d').hidden=$('d').options.length<3;
 $('intro').textContent=`${cards.length} amostras extraídas de legendas reais de ${names.join(', ')}.`;
 $('cards').hidden=false;
 $('q').addEventListener('input',filter);
 $('d').addEventListener('change',filter);
 filter();
}
start().catch(()=>{$('intro').textContent='Não foi possível carregar as referências. Recarregue a página.';});
