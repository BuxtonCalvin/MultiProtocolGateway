/*
 * Description: Dismiss button for the "an update replaced your protocol maps" banner.
 * File: protocol-replacement-notice.js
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
 * Used by partials/protocol_replacement_banner.html.  Dismissing removes the notice only; the saved copies of the maps stay in
 * config/backups/protocols/.
 */
(function () {
  'use strict';

  var banner = document.getElementById('mpg-replaced-banner');
  var button = document.getElementById('mpg-replaced-dismiss');
  if (!banner || !button) { return; }

  button.addEventListener('click', function () {
    button.disabled = true;
    fetch(banner.getAttribute('data-ack-url'), { method: 'POST', headers: { 'Cache-Control': 'no-cache' } })
      .then(function (response) {
        if (!response.ok) { throw new Error('HTTP ' + response.status); }
        banner.hidden = true;
      })
      .catch(function () {
        button.disabled = false;
        button.textContent = 'Could not dismiss - try again';
      });
  });
})();
