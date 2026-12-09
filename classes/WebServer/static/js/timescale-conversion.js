/*
 * Description: Client side of the TimescaleDB "Run data conversion now?" flow: posts the answer and drives the progress thermometer.
 * File: timescale-conversion.js
 *
 * Copyright 2026 Kevin Burke
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://apache.org
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

/*
 * Used by partials/timescale_conversion_modal.html (the banner and the persistent modal on every page) and by
 * pages/timescale_data_conversion.html (the Timescale DB -> Data Conversion tool page).
 *
 * The conversion runs on a background thread inside the MPG server, NOT inside an HTTP request, so closing the tab or
 * navigating away never interrupts it.  This script only (a) POSTs the admin's answer and (b) polls
 * GET /api/timescale/conversion/progress once a second to drive the thermometer.
 */
(function () {
  'use strict';

  var POLL_MS = 1000;
  var cancels = [];   // one cancel fn per active watcher: the banner and the tool page can both be watching at once

  function $(id) { return document.getElementById(id); }

  function fmtClock(seconds) {
    seconds = Math.max(0, Math.round(seconds || 0));
    var m = Math.floor(seconds / 60), s = seconds % 60;
    return m + ':' + (s < 10 ? '0' : '') + s;
  }

  function setText(el, text) { if (el) { el.textContent = text; } }

  /**
   * ui = { fill, phase, percent, elapsed, eta, activity, converted, error }  - element ids (strings); all optional.
   * Paints one progress snapshot into those elements.
   *
   * The bar is a position along the steps, not a clock.  A step that cannot measure itself (p.indeterminate) shows stripes, how
   * long it has run and what PostgreSQL is doing; only a step that counts its own work (decompressing chunks) shows an ETA.
   */
  function paint(ui, p) {
    var fill = $(ui.fill);
    if (fill) {
      fill.style.width = Math.min(100, Math.max(0, p.percent || 0)) + '%';
      fill.classList.toggle('tsconv-thermo-fill--error', !!(p.finished && p.ok === false));
      fill.classList.toggle('tsconv-thermo-fill--done', !!(p.finished && p.ok === true));
      fill.classList.toggle('tsconv-thermo-fill--indeterminate', !!p.indeterminate);
      var bar = fill.parentElement;
      if (bar) {
        bar.setAttribute('aria-valuenow', String(Math.round(p.percent || 0)));
      }
    }
    var phase = p.phase || '';
    if (p.protocols_total > 1 && p.protocol_name && p.running) {
      phase += '  (' + (p.protocols_done + 1) + ' of ' + p.protocols_total + ')';
    }
    setText($(ui.phase), phase);
    setText($(ui.percent), (p.percent < 10 ? (p.percent || 0).toFixed(1) : String(Math.round(p.percent))) + '%');
    setText($(ui.elapsed), 'Elapsed ' + fmtClock(p.elapsed_s));

    var detail = '';
    if (p.running) {
      if (p.eta_s != null) {
        detail = (p.eta_s < 90 ? 'about a minute' : 'about ' + Math.round(p.eta_s / 60) + ' min') + ' left in this step';
      } else if (p.indeterminate) {
        detail = 'This step has run ' + fmtClock(p.step_elapsed_s) + ' and cannot report progress';
      }
    }
    setText($(ui.eta), detail);
    setText($(ui.activity), p.running ? (p.activity || '') : '');

    var converted = $(ui.converted);
    if (converted) {
      var any = p.running && p.converted > 0;
      converted.hidden = !any;
      if (any) {
        converted.textContent = p.data_converted
          ? '\u2713 Your data is converted. The rollup views are catching up in the background; you do not need to wait for them.'
          : '\u2713 Data converted for ' + p.converted + ' of ' + p.protocols_total + ' protocols.';
      }
    }
  }

  function stop() { var c = cancels; cancels = []; c.forEach(function (fn) { fn(); }); }

  /**
   * Poll until the run finishes.  onDone(progress) is called once with the final snapshot.
   * A dropped connection (MPG restarting, laptop asleep) never stops the poll — the run keeps going server-side.
   */
  function watch(ui, onDone) {
    var timer = null;
    var failures = 0;
    var canceled = false;
    var sawRunning = false;
    var idlePolls = 0;
    function cancel() { canceled = true; if (timer) { clearTimeout(timer); timer = null; } }
    cancels.push(cancel);

    function tick() {
      fetch('/api/timescale/conversion/progress', { headers: { 'Cache-Control': 'no-cache' } })
        .then(function (r) {
          if (!r.ok) { throw new Error('HTTP ' + r.status); }
          return r.json();
        })
        .then(function (p) {
          if (canceled) { return; }
          failures = 0;
          setText($(ui.error), '');
          if (p.running) { sawRunning = true; idlePolls = 0; }
          paint(ui, p);

          if (p.finished) {
            cancel();
            if (onDone) { onDone(p); }
            return;
          }
          if (!p.running && !sawRunning) {
            // Nothing running and nothing finished: either the start request has not registered yet, or there is nothing to do.
            idlePolls += 1;
            if (idlePolls > 5) {
              cancel();
              if (onDone) { onDone({ finished: true, ok: p.state === 'none', nothing: true, error: p.state === 'none' ? null : 'The conversion did not start.', percent: p.percent || 0 }); }
              return;
            }
          }
          timer = setTimeout(tick, POLL_MS);
        })
        .catch(function () {
          if (canceled) { return; }
          failures += 1;
          setText($(ui.error), failures > 2 ? 'Lost contact with MPG — it may be restarting. The conversion keeps running; still trying…' : '');
          timer = setTimeout(tick, Math.min(5000, POLL_MS * (1 + failures)));
        });
    }
    tick();
  }

  function post(path) {
    return fetch(path, { method: 'POST', headers: { 'Cache-Control': 'no-cache' } }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (body) {
        if (!r.ok) { throw new Error(body.detail || ('HTTP ' + r.status)); }
        return body;
      });
    });
  }

  window.MpgTsConversion = {
    /** POST start, then watch.  onStarted() fires once the server accepted the request. */
    start: function (ui, onStarted, onDone, onFail) {
      post('/api/timescale/conversion/start')
        .then(function () { if (onStarted) { onStarted(); } watch(ui, onDone); })
        .catch(function (e) { if (onFail) { onFail(e.message || String(e)); } });
    },
    /** POST decline ("No"). */
    decline: function (onOk, onFail) {
      post('/api/timescale/conversion/decline')
        .then(function () { if (onOk) { onOk(); } })
        .catch(function (e) { if (onFail) { onFail(e.message || String(e)); } });
    },
    /** Attach to a run that is already in progress (page loaded mid-run). */
    watch: watch,
    stop: stop,
    paint: paint,
  };
})();
