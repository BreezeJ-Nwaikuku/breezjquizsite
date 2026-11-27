document.addEventListener('invalid', (e) => { e.target.classList.add('invalid'); }, true);

// Load confirm modal — handles any form with data-confirm
(function () {
  const s = document.createElement('script');
  s.src = '/static/js/confirm-modal.js';
  s.defer = true;
  document.head.appendChild(s);
  
})();