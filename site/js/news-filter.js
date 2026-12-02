const categories = [...document.querySelectorAll('.category-list button')];
const rows = [...document.querySelectorAll('.news-row')];
const empty = document.querySelector('.news-empty');

for (const button of categories) {
    button.addEventListener('click', () => {
        for (const category of categories) {
            category.setAttribute('aria-pressed', String(category === button));
        }
        for (const row of rows) {
            row.hidden = button.dataset.category !== 'all' && row.dataset.category !== button.dataset.category;
        }
        empty.hidden = rows.some(row => !row.hidden);
    });
}
