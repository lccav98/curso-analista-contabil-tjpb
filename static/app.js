document.querySelectorAll('a[href^="#"]').forEach(link=>link.addEventListener('click',()=>document.body.classList.add('has-navigated')));
const observer=new IntersectionObserver(entries=>entries.forEach(entry=>{if(entry.isIntersecting)entry.target.classList.add('is-visible')}),{threshold:.12});
document.querySelectorAll('.method-grid article,.path-row,.study-card,.book-section').forEach(el=>observer.observe(el));
