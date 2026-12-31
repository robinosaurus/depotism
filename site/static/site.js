// Station suggestions as you type. The form works without this.
for (const input of document.querySelectorAll('.station input')) {
  const list = document.createElement('ul');
  list.id = input.id + '-list'; list.role = 'listbox'; list.hidden = true; list.ariaLabel = 'Stations';
  input.after(list);
  for (const [k, v] of Object.entries({role: 'combobox', 'aria-expanded': 'false', 'aria-controls': list.id, 'aria-autocomplete': 'list'})) input.setAttribute(k, v);
  let at = -1, asked = 0, timer;

  const close = () => { asked++; clearTimeout(timer); list.hidden = true; at = -1; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); };
  const pick = option => { input.value = option.dataset.value; close(); };
  const mark = n => {
    const all = [...list.children];
    at = (n + all.length) % all.length;
    all.forEach((o, k) => o.setAttribute('aria-selected', k === at));
    input.setAttribute('aria-activedescendant', all[at].id);
    all[at].scrollIntoView({block: 'nearest'});
  };
  const ask = async () => {
    const mine = ++asked, text = input.value.trim();
    if (text.length < 2) return close();
    try {
      const found = await (await fetch('/stations.json?q=' + encodeURIComponent(text))).json();
      if (mine !== asked) return;
      if (!found.length) return close();
      list.replaceChildren(...found.map(([code, name], n) => {
        const o = document.createElement('li'), c = document.createElement('span');
        o.id = `${list.id}-${n}`; o.role = 'option'; o.dataset.value = `${name} (${code})`; o.setAttribute('aria-selected', 'false');
        c.textContent = code; o.append(name + ' ', c);
        o.addEventListener('mousedown', e => { e.preventDefault(); pick(o); });
        return o;
      }));
      at = -1; list.hidden = false; input.setAttribute('aria-expanded', 'true');
    } catch { if (mine === asked) close(); }
  };
  input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(ask, 120); });
  input.addEventListener('focus', () => input.select());
  input.addEventListener('blur', close);
  input.addEventListener('keydown', e => {
    if (list.hidden) return;
    if (e.key === 'ArrowDown') { e.preventDefault(); mark(at + 1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); mark(at < 0 ? -1 : at - 1); }
    else if (e.key === 'Enter' && at >= 0) { e.preventDefault(); pick(list.children[at]); }
    else if (e.key === 'Escape') { e.preventDefault(); close(); }
  });
}
