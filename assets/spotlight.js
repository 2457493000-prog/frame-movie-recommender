// Streamlit calls this renderer again when the background download finishes.
export default function render({parentElement, data}) {
    const root = parentElement.querySelector('.frame-reel');
    const stage = root.querySelector('.reel-stage');
    if (stage.frameSlides !== data.slides) {
        stage.innerHTML = data.slides;
        stage.frameSlides = data.slides;
        root.dataset.index = '0';
    }
    const slides = Array.from(stage.children);
    const controls = root.querySelector('.reel-controls');
    controls.hidden = slides.length < 2;
    if (controls.hidden) return;

    const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
    const playback = controls.querySelector('[data-action="playback"]');
    const counter = controls.querySelector('output');
    let current = Number(root.dataset.index || 0);
    let paused = root.dataset.paused === undefined ? motion.matches : root.dataset.paused === 'true';
    let timer;
    let movements = [];

    function schedule() {
        clearTimeout(timer);
        if (!paused && !document.hidden) timer = setTimeout(() => advance(1), 6000);
    }

    function display() {
        slides.forEach((slide, index) => {
            slide.hidden = index !== current;
            slide.setAttribute('aria-hidden', String(index !== current));
        });
        counter.textContent = (current + 1) + ' / ' + slides.length;
        playback.textContent = paused ? '▶' : 'Ⅱ';
        playback.setAttribute('aria-label', paused ? 'Play slideshow' : 'Pause slideshow');
    }

    function advance(direction) {
        movements.forEach(animation => animation.cancel());
        const previous = slides[current];
        current = (current + direction + slides.length) % slides.length;
        root.dataset.index = String(current);
        display();
        if (!motion.matches) {
            // Move both panels exactly one width, including the last-to-first transition.
            previous.hidden = false;
            const options = {duration: 520, easing: 'ease-in-out'};
            movements = [
                previous.animate([{transform: 'translateX(0)'}, {transform: 'translateX(' + (-100 * direction) + '%)'}], options),
                slides[current].animate([{transform: 'translateX(' + (100 * direction) + '%)'}, {transform: 'translateX(0)'}], options),
            ];
            movements[0].onfinish = () => { previous.hidden = true; };
        }
        schedule();
    }

    // The controls run entirely in the browser; a slide change never reruns Python.
    function handleClick(event) {
        const action = event.target.closest('button')?.dataset.action;
        if (!action) return;
        if (action === 'playback') {
            paused = !paused;
            root.dataset.paused = String(paused);
            display();
            schedule();
        } else {
            advance(action === 'next' ? 1 : -1);
        }
    }
    controls.addEventListener('click', handleClick);
    document.addEventListener('visibilitychange', schedule);
    display();
    schedule();
    return () => {
        clearTimeout(timer);
        movements.forEach(animation => animation.cancel());
        controls.removeEventListener('click', handleClick);
        document.removeEventListener('visibilitychange', schedule);
    };
}
