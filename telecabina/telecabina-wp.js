(function () {
  'use strict';
  var url = 'https://borisdiaduch.github.io/rninteractivo/telecabina/telecabina.js?v=16';

  // WordPress puede insertar el JS antes del HTML del bloque.
  function iniciar() {
    var nota = document.getElementById('rnTv');
    if (!nota || nota.hasAttribute('data-amancay')) return;
    if (!nota.querySelector('#tcStage') || !nota.querySelector('#mapSvg')) {
      console.warn('[telecabina] Falta el visor o el mapa en el HTML de la nota.');
      return;
    }
    nota.setAttribute('data-amancay', 'cargando');

    // La barra inferior del diario ya incluye el área segura del teléfono.
    var cabecera = document.getElementById('sticky-header') || document.getElementById('rn-header');
    var inferior = document.querySelector('nav.bottom-nav');
    function ajustar() {
      if (cabecera) {
        var y = parseFloat(getComputedStyle(cabecera).top) || 0;
        var alto = Math.ceil(cabecera.getBoundingClientRect().height + y);
        if (alto > 0) nota.style.setProperty('--nav-height', alto + 'px');
      }
      if (inferior) {
        var pie = Math.ceil(inferior.getBoundingClientRect().height);
        nota.style.setProperty('--rn-pie', (pie ? pie + 4 : 0) + 'px');
      }
    }
    ajustar();
    if (window.ResizeObserver) {
      var cambios = new ResizeObserver(ajustar);
      if (cabecera) cambios.observe(cabecera);
      if (inferior) cambios.observe(inferior);
    }
    window.addEventListener('resize', ajustar, {passive: true});

    if (document.querySelector('script[data-telecabina],script[src="' + url + '"]')) return;
    var visor = nota.querySelector('.tc3d');
    if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) visor.classList.add('tc-run');
    var script = document.createElement('script');
    script.type = 'module';
    script.src = url;
    script.crossOrigin = 'anonymous';
    script.setAttribute('data-telecabina', '');
    script.onload = function () { nota.setAttribute('data-amancay', 'lista'); };
    script.onerror = function () {
      nota.setAttribute('data-amancay', 'error');
      visor.classList.remove('tc-run');
      var mensaje = nota.querySelector('#tcLoading');
      if (mensaje) mensaje.textContent = 'No se pudo cargar el modelo 3D.';
      var grafico = nota.querySelector('#compara');
      if (grafico) grafico.classList.remove('pre');
      console.error('[telecabina] Error al cargar el módulo o sus dependencias.', url);
    };
    document.head.appendChild(script);
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar, {once:true});
  } else {
    iniciar();
  }
})();
