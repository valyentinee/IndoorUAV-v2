const video = document.querySelector('#project-video');
const playButton = document.querySelector('.video-play');
const demo = document.querySelector('#demo');

playButton.hidden = false;
video.addEventListener('play', () => { playButton.hidden = true; });

document.querySelectorAll('[data-video-start]').forEach((control) => {
  control.addEventListener('click', (event) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    demo.scrollIntoView({ block: 'nearest' });
    video.currentTime = Number(control.dataset.videoStart);
    video.play().catch(() => video.focus({ preventScroll: true }));
  });
});
