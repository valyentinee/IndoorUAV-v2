const video = document.getElementById('project-video');
const playDemo = document.getElementById('play-demo');

// The native player works on its own if JavaScript is unavailable.
playDemo.hidden = false;
video.controls = false;

playDemo.addEventListener('click', () => {
  playDemo.hidden = true;
  video.controls = true;
  const bounds = video.getBoundingClientRect();
  if (bounds.top < 0 || bounds.bottom > window.innerHeight) {
    video.scrollIntoView({ block: 'center' });
  }
  video.focus({ preventScroll: true });
  video.play().catch(() => {
    // Native controls let the viewer retry if loading was interrupted.
    video.controls = true;
  });
});

const navigation = document.querySelector('.topbar');
const menuButton = navigation.querySelector('.mobile-nav');

function toggleMenu(open) {
  menuButton.setAttribute('aria-expanded', open);
  navigation.classList.toggle('expanded', open);
}

menuButton.addEventListener('click', () => toggleMenu(!navigation.classList.contains('expanded')));
document.addEventListener('click', event => {
  if (!menuButton.contains(event.target)) toggleMenu(false);
});
navigation.addEventListener('keydown', event => {
  if (event.key === 'Escape' && navigation.classList.contains('expanded')) {
    toggleMenu(false);
    menuButton.focus();
  }
});

function selectButton(group, selected) {
  for (const button of group.querySelectorAll('button')) {
    button.setAttribute('aria-pressed', String(button === selected));
  }
}

function switchButtons(id, apply) {
  const group = document.getElementById(id);
  group.addEventListener('click', (event) => {
    const selected = event.target.closest('button');
    if (!selected) return;
    selectButton(group, selected);
    apply(selected);
  });
}

function showModal(dialog) {
  video.pause();
  dialog.showModal();
}

const abstract = document.getElementById('abstract');
document.querySelector('.read-abstract').addEventListener('click', () => showModal(abstract));
document.querySelectorAll('dialog').forEach(dialog => {
  dialog.addEventListener('click', event => {
    if (event.target !== dialog) return;
    const rect = dialog.getBoundingClientRect();
    if (event.clientX < rect.left || event.clientX > rect.right ||
        event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
  });
});

const zoom = document.getElementById('enlarged');
document.querySelectorAll('.interiors button').forEach(button => {
  button.addEventListener('click', () => {
    const source = button.querySelector('img');
    const image = zoom.querySelector('img');
    image.src = source.src;
    image.alt = source.alt;
    showModal(zoom);
  });
});

switchButtons('select-lab', button => {
  for (const name of ['geometry','cameras']) {
    const hidden = name !== button.dataset.panel;
    document.getElementById(name).hidden = hidden;
    document.getElementById(name + '-text').hidden = hidden;
  }
});
const slider = document.getElementById('split-position');
slider.addEventListener('input', () => {
  slider.parentElement.style.setProperty('--reveal', slider.value + '%');
});

const facing = ['The white sofa.', 'The sofa.', 'The dining table.', 'The kitchen entrance.', 'The bathroom interior.'];
switchButtons('keyframes', button => {
  const frame = Number(button.dataset.frame);
  const focusImage = document.getElementById('selected-frame');
  const thumbnail = button.querySelector('img');
  focusImage.src = thumbnail.src;
  focusImage.alt = thumbnail.alt;
  document.getElementById('frame-title').textContent = 'K' + (frame + 1);
  document.getElementById('frame-answer').textContent = facing[frame];
  document.getElementById('segment-a').classList.toggle('active-segment', frame <= 2);
  document.getElementById('segment-b').classList.toggle('active-segment', frame >= 2);
});

const instruction = document.getElementById('instruction');
const styles = {
  Natural: instruction.textContent,
  Concise: 'Turn left beside the sofa to face the dining table, fly forward into the hallway, then turn slightly right to face the bathroom at the far end.',
  Detailed: 'Begin beside the dark green sofa in the living room, facing the white sofa with the coffee table in the foreground. Turn left in place so the sofa is now on your right and the dining table and chair come into view in the distance. Fly forward from the sofa toward the dining area and continue into the hallway, where a doorway sits along the left wall. Finish by turning slightly right so you are facing the bathroom interior at the far end of the hallway, with the toilet visible in the distance.',
  Casual: 'You’re next to the dark green sofa, looking at the white one. Turn left so the dining table is out in front of you, then fly straight ahead into the hallway — there’s a doorway on your left. Swing slightly right and stop facing the bathroom at the end of the hall.'
};
switchButtons('select-style', button => {
  instruction.textContent = styles[button.textContent];
});

switchButtons('select-region', button => {
  const state = button.dataset.state;
  document.getElementById('map').dataset.state = state;
  document.getElementById('region-explanation').textContent = state === 'inside'
    ? 'The drone stops farther from the goal, but both points lie in the purple region. RoomSR counts this as a success even if the endpoint falls beyond the distance threshold.'
    : 'The stop lies in the neighboring pink region. A distance threshold could count it as a success. RoomSR marks it as a miss.';
});

switchButtons('select-result', button => {
  document.querySelectorAll('.result').forEach(panel => {
    panel.hidden = panel.id !== button.dataset.panel;
  });
});
