;(function () {
  const SITE = [
    {
      type: 'link',
      label: 'Library',
      href: 'index.html',
      icon: '◈',
    },
    { type: 'divider', label: 'Explainers' },
    { type: 'link', num: '01', label: 'Performance Guide', href: 'performance-guide.html' },
    { type: 'link', num: '02', label: 'Training Loop', href: 'training-loop.html' },
    { type: 'link', num: '03', label: 'Cortex Library', href: 'cortex-architecture.html' },
    { type: 'link', num: '04', label: 'Baseline Benchmark', href: 'baseline-benchmark.html' },
    { type: 'link', num: '05', label: 'Teacher Benchmark', href: 'teacher-benchmark.html' },
    { type: 'link', num: '06', label: 'Training Harness', href: 'training-harness.html' },
    { type: 'link', num: '07', label: 'Cogents', href: 'cogents.html' },
    { type: 'divider', label: 'Missions' },
    {
      type: 'mission',
      label: 'CUDA Teacher Speed',
      href: 'mission-cuda-teacher-speed.html',
      status: 'active',
      children: [
        { label: 'DINKY-001 · Baseline', href: 'exp-dinky-001-baseline.html', verdict: 'refuted' },
        { label: 'DINKY-002 · Map 64×64', href: 'exp-dinky-002-map-64.html', verdict: 'confirmed' },
        { label: 'DINKY-003 · Runtime Map', href: 'exp-dinky-003-runtime-map.html', verdict: 'confirmed' },
        { label: 'DINKY-004 · nim vs cuda', href: 'exp-dinky-004-nim-comparison.html', verdict: 'confirmed' },
      ],
    },
    {
      type: 'mission',
      label: 'Perf Optimization',
      href: 'mission-perf-optimization.html',
      status: 'concluded',
      children: [{ label: 'EXP-001 · BF16 Autocast', href: 'exp-001-bf16-autocast.html', verdict: 'confirmed' }],
    },
    { type: 'divider', label: 'Templates' },
    { type: 'link', label: 'Mission Template', href: 'mission-template.html' },
    { type: 'link', label: 'Experiment Template', href: 'experiment-template.html' },
  ]

  const current = window.location.pathname.split('/').pop() || 'index.html'

  function isActive(href) {
    return href === current
  }
  function isParentActive(node) {
    return node.children && node.children.some((c) => isActive(c.href))
  }

  function statusDot(status) {
    const colors = { active: '#166534', concluded: '#8a6218', abandoned: '#b91c1c' }
    const c = colors[status] || '#aaa'
    return `<span style="display:inline-block;width:6px;height:6px;border-radius:50%;background:${c};margin-right:6px;flex-shrink:0;margin-top:1px"></span>`
  }

  function verdictDot(verdict) {
    const map = { confirmed: '#166534', refuted: '#b91c1c', partial: '#8a6218' }
    const c = map[verdict] || '#aaa'
    return `<span style="display:inline-block;width:5px;height:5px;border-radius:1px;background:${c};margin-right:6px;flex-shrink:0"></span>`
  }

  let html = `<div class="sn-logo"><a href="index.html">Metta RL</a></div>`

  for (const node of SITE) {
    if (node.type === 'divider') {
      html += `<div class="sn-divider">${node.label}</div>`
    } else if (node.type === 'link') {
      const active = isActive(node.href)
      html += `
        <a class="sn-item${active ? ' active' : ''}" href="${node.href}">
          ${node.icon ? `<span class="sn-icon">${node.icon}</span>` : node.num ? `<span class="sn-num">${node.num}</span>` : `<span class="sn-num">—</span>`}
          <span class="sn-label">${node.label}</span>
        </a>`
    } else if (node.type === 'mission') {
      const mActive = isActive(node.href)
      const childActive = isParentActive(node)
      const open = mActive || childActive
      html += `
        <a class="sn-item sn-mission${mActive ? ' active' : ''}" href="${node.href}">
          ${statusDot(node.status)}
          <span class="sn-label">${node.label}</span>
          <span class="sn-status">${node.status}</span>
        </a>`
      if (node.children) {
        for (const child of node.children) {
          const cActive = isActive(child.href)
          html += `
            <a class="sn-item sn-child${cActive ? ' active' : ''}" href="${child.href}">
              <span class="sn-child-indent">└</span>
              ${child.verdict ? verdictDot(child.verdict) : ''}
              <span class="sn-label">${child.label}</span>
            </a>`
        }
      }
    }
  }

  const css = `
    #site-sidebar {
      position: fixed;
      top: 0; left: 0; bottom: 0;
      width: 220px;
      background: #fafafa;
      border-right: 1px solid rgba(10,10,10,0.09);
      overflow-y: auto;
      z-index: 1000;
      font-family: 'Space Mono', monospace;
      padding: 0 0 48px;
      display: flex;
      flex-direction: column;
    }
    #site-sidebar::-webkit-scrollbar { width: 0; }

    .sn-logo {
      padding: 28px 20px 20px;
      border-bottom: 1px solid rgba(10,10,10,0.07);
      margin-bottom: 8px;
    }
    .sn-logo a {
      font-size: 9px;
      letter-spacing: 5px;
      text-transform: uppercase;
      color: #8a6218;
      text-decoration: none;
      font-weight: 700;
    }

    .sn-divider {
      font-size: 7px;
      letter-spacing: 4px;
      text-transform: uppercase;
      color: rgba(10,10,10,0.28);
      padding: 18px 20px 6px;
    }

    .sn-item {
      display: flex;
      align-items: flex-start;
      gap: 8px;
      padding: 7px 20px;
      text-decoration: none;
      color: rgba(10,10,10,0.48);
      font-size: 9px;
      line-height: 1.4;
      transition: color 0.12s, background 0.12s;
      border-left: 2px solid transparent;
    }
    .sn-item:hover { color: rgba(10,10,10,0.8); background: rgba(138,98,24,0.04); }
    .sn-item.active {
      color: #8a6218;
      border-left-color: #8a6218;
      background: rgba(138,98,24,0.06);
    }

    .sn-num {
      font-size: 7px;
      letter-spacing: 1px;
      color: rgba(10,10,10,0.22);
      padding-top: 1px;
      min-width: 16px;
      flex-shrink: 0;
    }
    .sn-item.active .sn-num { color: rgba(138,98,24,0.5); }

    .sn-icon { font-size: 10px; min-width: 16px; flex-shrink: 0; padding-top: 0; }

    .sn-label { flex: 1; letter-spacing: 0.3px; }

    .sn-mission { align-items: center; }

    .sn-status {
      font-size: 6px;
      letter-spacing: 2px;
      text-transform: uppercase;
      color: rgba(10,10,10,0.22);
      padding: 2px 5px;
      border: 1px solid rgba(10,10,10,0.1);
      flex-shrink: 0;
    }
    .sn-item.active .sn-status { border-color: rgba(138,98,24,0.3); color: rgba(138,98,24,0.5); }

    .sn-child {
      padding-left: 28px;
      font-size: 8.5px;
    }
    .sn-child-indent {
      color: rgba(10,10,10,0.15);
      font-size: 9px;
      flex-shrink: 0;
    }

    body { margin-left: 220px !important; }

    @media (max-width: 720px) {
      #site-sidebar { display: none; }
      body { margin-left: 0 !important; }
    }
  `

  const style = document.createElement('style')
  style.textContent = css
  document.head.appendChild(style)

  const sidebar = document.createElement('nav')
  sidebar.id = 'site-sidebar'
  sidebar.innerHTML = html
  document.body.insertAdjacentElement('afterbegin', sidebar)
})()
