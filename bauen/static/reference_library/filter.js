// Search and discipline filter of the reference library.
// Kept in its own file because the server's Content-Security-Policy blocks inline scripts.
const $=id=>document.getElementById(id);
const cards=[...document.querySelectorAll('#cards article')];
function filter(){
 const term=$('q').value.trim().toLocaleLowerCase('pt-BR'),discipline=$('d').value;
 for(const card of cards)card.hidden=Boolean(discipline&&card.dataset.disc!==discipline)||!card.dataset.search.includes(term);
 const shown=cards.filter(card=>!card.hidden).length;
 $('counter').textContent=`${shown} ${shown===1?'referência':'referências'}`;
}
$('q').addEventListener('input',filter);
$('d').addEventListener('change',filter);
filter();
