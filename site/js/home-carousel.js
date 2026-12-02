const photo = document.querySelector('#main-carousel-img');
const hero = document.querySelector('.home-hero');
const slides = [...hero.querySelectorAll('[data-slide]')];
const images = ['/images/轮播图1.PNG', '/images/轮播图2.jpg', '/images/轮播图3.jpg'];
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
let selected = 0;
let timer;

function show(index) {
    selected = index;
    photo.src = images[index];
    slides.forEach((button, slide) => button.setAttribute('aria-pressed', String(slide === index)));
}

function stop() {
    clearInterval(timer);
}

function resume() {
    stop();
    if (!reducedMotion.matches && !hero.matches(':hover, :focus-within')) {
        timer = setInterval(() => show((selected + 1) % images.length), 8000);
    }
}

slides.forEach((button, index) => button.addEventListener('click', () => show(index)));
hero.addEventListener('mouseenter', stop);
hero.addEventListener('mouseleave', resume);
hero.addEventListener('focusin', stop);
hero.addEventListener('focusout', () => requestAnimationFrame(resume));
reducedMotion.addEventListener('change', resume);
resume();
