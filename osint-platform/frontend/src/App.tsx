import { useEffect, useRef, useState } from 'react';
import cytoscape from 'cytoscape';

const initialData = {
  nodes: [
    { id: "1", label: "example.com", type: "domain", attrs: { registrar: "GoDaddy", created: "2005-01-15", country: "US" } },
    { id: "2", label: "93.184.216.34", type: "ip", attrs: { asn: "AS15133", org: "Edgecast", country: "US", city: "Norwell" } },
    { id: "3", label: "admin@example.com", type: "email", attrs: { provider: "self-hosted", breach: ["LinkedIn2012", "Adobe2013"] } },
    { id: "4", label: "CVE-2024-1234", type: "cve", attrs: { severity: "High", cvss: 8.5, published: "2024-03-10" } },
    { id: "5", label: "mail.example.com", type: "domain", attrs: { registrar: "GoDaddy", type: "MX record" } },
  ],
  edges: [
    { source: "1", target: "2", label: "resolves_to" },
    { source: "1", target: "3", label: "has_contact" },
    { source: "2", target: "4", label: "vulnerable_to" },
    { source: "1", target: "5", label: "has_subdomain" },
  ]
};

const expansionTemplates: Record<string, Array<{ type: string; labelGen: (parent: string) => string; edgeLabel: string }>> = {
  domain: [
    { type: 'ip', labelGen: (p) => `${Math.floor(Math.random()*223)+1}.${Math.floor(Math.random()*255)}.${Math.floor(Math.random()*255)}.${Math.floor(Math.random()*255)}`, edgeLabel: 'resolves_to' },
    { type: 'email', labelGen: (p) => `admin@${p}`, edgeLabel: 'has_contact' },
    { type: 'domain', labelGen: (p) => `sub.${p}`, edgeLabel: 'has_subdomain' },
  ],
  ip: [
    { type: 'domain', labelGen: () => `host-${Math.floor(Math.random()*100)}.example.net`, edgeLabel: 'hosts' },
    { type: 'cve', labelGen: () => `CVE-2024-${Math.floor(Math.random()*9999)}`, edgeLabel: 'vulnerable_to' },
  ],
  email: [
    { type: 'domain', labelGen: (p) => p.split('@')[1], edgeLabel: 'registered_at' },
  ],
  cve: [
    { type: 'ip', labelGen: () => `${Math.floor(Math.random()*223)+1}.0.0.${Math.floor(Math.random()*255)}`, edgeLabel: 'affects' },
  ],
};

const typeColors: Record<string, string> = {
  domain: '#3498db',
  ip: '#2ecc71',
  email: '#9b59b6',
  cve: '#e74c3c',
  url: '#f39c12',
};

const typeIcons: Record<string, string> = {
  domain: '🌐',
  ip: '🖥️',
  email: '📧',
  cve: '🛡️',
  url: '🔗',
};

function App() {
  const cyRef = useRef<HTMLDivElement>(null);
  const cyInstance = useRef<ReturnType<typeof cytoscape> | null>(null);
  const longPressTimer = useRef<number | null>(null);

  const [selectedNode, setSelectedNode] = useState<any>(null);
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const [contextMenu, setContextMenu] = useState<{ x: number; y: number; nodeId: string } | null>(null);
  const [searchValue, setSearchValue] = useState('');
  const [hiddenTypes, setHiddenTypes] = useState<Set<string>>(new Set());
  const [stats, setStats] = useState({ nodes: 0, edges: 0 });

  useEffect(() => {
    if (!cyRef.current) return;

    // Явно вычисляем размеры контейнера
    const containerWidth = window.innerWidth;
    const containerHeight = window.innerHeight;

    const cy = cytoscape({
      container: cyRef.current,
      // Явно задаем размеры
      style: [],
      elements: [
        ...initialData.nodes.map(n => ({ data: { id: n.id, label: n.label, type: n.type, attrs: n.attrs } })),
        ...initialData.edges.map(e => ({ data: { source: e.source, target: e.target, label: e.label } }))
      ],
      // Критически важные настройки для touch
      userPanningEnabled: true,
      userZoomingEnabled: true,
      boxSelectionEnabled: false,
      autoungrabify: false,
      autounselectify: false,
      // Включаем touch events явно
      touchTapThreshold: 10,
      tapThreshold: 250,
      style: [
        {
          selector: 'node',
          style: {
            'label': 'data(label)',
            'background-color': (ele: any) => typeColors[ele.data('type')] || '#95a5a6',
            'color': '#fff',
            'text-valign': 'center',
            'text-halign': 'center',
            'width': 55,
            'height': 55,
            'font-size': '11px',
            'text-wrap': 'ellipsis',
            'text-max-width': '80px',
            'border-width': 2,
            'border-color': '#fff',
            'text-outline-width': 1,
            'text-outline-color': '#000',
          }
        },
        {
          selector: 'edge',
          style: {
            'label': 'data(label)',
            'width': 2,
            'line-color': '#555',
            'target-arrow-color': '#555',
            'target-arrow-shape': 'triangle',
            'curve-style': 'bezier',
            'font-size': '9px',
            'text-rotation': 'autorotate',
            'color': '#888',
            'text-outline-width': 2,
            'text-outline-color': '#1e1e1e',
          }
        },
        {
          selector: 'node:selected',
          style: {
            'border-color': '#f39c12',
            'border-width': 4,
            'width': 60,
            'height': 60,
            'z-index': 999,
          }
        }
      ],
      layout: { name: 'cose', animate: true, animationDuration: 600, nodeRepulsion: () => 9000, idealEdgeLength: () => 130, gravity: 0.3 }
    });

    cyInstance.current = cy;
    
    // Принудительно пересчитываем размеры после инициализации
    setTimeout(() => {
      cy.resize();
      cy.fit();
    }, 100);

    updateStats(cy);

    // Обработка тапа на узел (работает и на touch, и на mouse)
    cy.on('tap', 'node', (evt) => {
      const node = evt.target;
      setSelectedNode({
        id: node.id(),
        label: node.data('label'),
        type: node.data('type'),
        attrs: node.data('attrs') || {},
      });
    });

    // Тап на фон — снять выделение
    cy.on('tap', (evt) => {
      if (evt.target === cy) {
        cy.elements().unselect();
        setSelectedNode(null);
        setContextMenu(null);
      }
    });

    // Двойной тап — раскрыть узел
    cy.on('dbltap', 'node', (evt) => {
      expandNode(evt.target.id());
    });

    // Правый клик (для ПК)
    cy.on('cxttap', 'node', (evt) => {
      const node = evt.target;
      const pos = evt.renderedPosition || evt.position;
      setContextMenu({ x: pos.x, y: pos.y, nodeId: node.id() });
    });

    // Resize handler для адаптации к изменению размеров экрана
    const handleResize = () => {
      if (cyInstance.current) {
        cyInstance.current.resize();
        cyInstance.current.fit();
      }
    };

    window.addEventListener('resize', handleResize);

    return () => {
      window.removeEventListener('resize', handleResize);
      cy.destroy();
    };
  }, []);

  useEffect(() => {
    if (!cyInstance.current) return;
    cyInstance.current.nodes().forEach(node => {
      const type = node.data('type');
      node.style('display', hiddenTypes.has(type) ? 'none' : 'element');
    });
    cyInstance.current.edges().forEach(edge => {
      const srcHidden = hiddenTypes.has(edge.source().data('type'));
      const tgtHidden = hiddenTypes.has(edge.target().data('type'));
      edge.style('display', (srcHidden || tgtHidden) ? 'none' : 'element');
    });
  }, [hiddenTypes]);

  const updateStats = (cy: any) => {
    setStats({ nodes: cy.nodes().length, edges: cy.edges().length });
  };

  const expandNode = (nodeId: string) => {
    const cy = cyInstance.current;
    if (!cy) return;
    const node = cy.getElementById(nodeId);
    const type = node.data('type');
    const label = node.data('label');
    const templates = expansionTemplates[type] || [];
    
    const newElements: any[] = [];
    let nextId = cy.nodes().length + 1;
    
    templates.forEach(tpl => {
      const newLabel = tpl.labelGen(label);
      const newId = `node_${nextId++}`;
      newElements.push({ data: { id: newId, label: newLabel, type: tpl.type, attrs: {} } });
      newElements.push({ data: { source: nodeId, target: newId, label: tpl.edgeLabel } });
    });

    if (newElements.length > 0) {
      cy.add(newElements);
      cy.elements().layout({ name: 'cose', animate: true, animationDuration: 500, nodeRepulsion: () => 9000, idealEdgeLength: () => 130 }).run();
      updateStats(cy);
    }
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchValue.trim() || !cyInstance.current) return;
    
    const cy = cyInstance.current;
    const value = searchValue.trim();
    const type = detectType(value);
    const newId = `node_${Date.now()}`;
    
    cy.add({ data: { id: newId, label: value, type, attrs: {} } });
    cy.getElementById(newId).select();
    setSelectedNode({ id: newId, label: value, type, attrs: {} });
    
    cy.animate({ center: { eles: cy.getElementById(newId) }, duration: 300 });
    updateStats(cy);
    setSearchValue('');
  };

  const detectType = (value: string): string => {
    if (/^\d{1,3}(\.\d{1,3}){3}$/.test(value)) return 'ip';
    if (value.includes('@')) return 'email';
    if (value.startsWith('http')) return 'url';
    return 'domain';
  };

  const handleExport = () => {
    if (!cyInstance.current) return;
    const png = cyInstance.current.png({ bg: '#1e1e1e', full: true, scale: 2 });
    const link = document.createElement('a');
    link.href = png;
    link.download = `osint-graph-${Date.now()}.png`;
    link.click();
  };

  const handleTouchStart = (e: React.TouchEvent) => {
    const touch = e.touches[0];
    longPressTimer.current = window.setTimeout(() => {
      const rect = cyRef.current!.getBoundingClientRect();
      const renderedPos = { x: touch.clientX - rect.left, y: touch.clientY - rect.top };
      const cy = cyInstance.current!;
      const ele = cy.renderer().elementFromPoint(renderedPos.x, renderedPos.y);
      if (ele && ele.isNode()) {
        setContextMenu({ x: touch.clientX, y: touch.clientY, nodeId: ele.id() });
      }
    }, 600);
  };

  const handleTouchEnd = () => {
    if (longPressTimer.current) {
      clearTimeout(longPressTimer.current);
      longPressTimer.current = null;
    }
  };

  const toggleType = (type: string) => {
    setHiddenTypes(prev => {
      const next = new Set(prev);
      if (next.has(type)) next.delete(type);
      else next.add(type);
      return next;
    });
  };

  return (
    <div style={{ width: '100vw', height: '100vh', overflow: 'hidden', fontFamily: 'system-ui, -apple-system, sans-serif', background: '#1e1e1e', color: '#e0e0e0', position: 'relative' }}>
      
      {/* Верхняя панель */}
      <div style={{
        position: 'absolute', top: 0, left: 0, right: 0, height: '52px',
        display: 'flex', alignItems: 'center', gap: '12px',
        padding: '0 15px', background: 'rgba(30, 30, 30, 0.95)',
        zIndex: 20, borderBottom: '1px solid #333'
      }}>
        <span style={{ fontWeight: 600, fontSize: '16px', whiteSpace: 'nowrap' }}>🔍 OSINT</span>
        
        <form onSubmit={handleSearchSubmit} style={{ flex: 1, maxWidth: '500px', display: 'flex', gap: '8px' }}>
          <input
            type="text"
            value={searchValue}
            onChange={(e) => setSearchValue(e.target.value)}
            placeholder="Введите домен, IP, email или URL..."
            style={{
              flex: 1, padding: '8px 12px', background: '#2d2d30', border: '1px solid #444',
              borderRadius: '6px', color: '#e0e0e0', fontSize: '14px', outline: 'none'
            }}
          />
          <button type="submit" style={topBtnStyle}>➕</button>
        </form>

        <div style={{ marginLeft: 'auto', display: 'flex', gap: '8px' }}>
          <button onClick={handleExport} style={topBtnStyle} title="Экспорт в PNG">📷</button>
          <button onClick={() => setIsSidebarOpen(true)} style={topBtnStyle} title="Инструменты">☰</button>
        </div>
      </div>

      {/* Контейнер графа с явными размерами */}
      <div 
        ref={cyRef}
        onTouchStart={handleTouchStart}
        onTouchEnd={handleTouchEnd}
        onTouchMove={handleTouchEnd}
        style={{ 
          position: 'absolute',
          top: '52px',
          left: 0,
          right: 0,
          bottom: 0,
          width: '100%',
          height: 'calc(100vh - 52px)',
          cursor: 'grab'
        }}
      />

      {/* Счётчик объектов */}
      <div style={{
        position: 'absolute', top: '62px', left: '15px', zIndex: 15,
        background: 'rgba(30,30,30,0.9)', padding: '6px 12px', borderRadius: '6px',
        fontSize: '12px', color: '#888', border: '1px solid #333'
      }}>
        <span style={{ color: '#4fc1ff' }}>{stats.nodes}</span> узлов · <span style={{ color: '#4fc1ff' }}>{stats.edges}</span> связей
      </div>

      {/* Легенда с фильтрами */}
      <div style={{
        position: 'absolute', bottom: 20, left: 20, zIndex: 15,
        background: 'rgba(30,30,30,0.9)', padding: '10px', borderRadius: '8px',
        border: '1px solid #333', fontSize: '12px'
      }}>
        <div style={{ color: '#888', marginBottom: '6px', fontWeight: 600 }}>Типы</div>
        {Object.entries(typeColors).map(([type, color]) => (
          <label key={type} style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px', cursor: 'pointer', opacity: hiddenTypes.has(type) ? 0.4 : 1 }}>
            <input type="checkbox" checked={!hiddenTypes.has(type)} onChange={() => toggleType(type)} style={{ accentColor: color }} />
            <span style={{ width: '10px', height: '10px', borderRadius: '50%', background: color, display: 'inline-block' }} />
            <span>{typeIcons[type]} {type}</span>
          </label>
        ))}
      </div>

      {/* Кнопки зума */}
      <div style={{ position: 'absolute', bottom: 20, right: 20, zIndex: 15, display: 'flex', flexDirection: 'column', gap: '8px' }}>
        <button onClick={() => cyInstance.current?.zoom(cyInstance.current.zoom() * 1.3)} style={fabStyle}>+</button>
        <button onClick={() => cyInstance.current?.zoom(cyInstance.current.zoom() / 1.3)} style={fabStyle}>−</button>
        <button onClick={() => cyInstance.current?.fit(undefined, 50)} style={fabStyle}>⊙</button>
      </div>

      {/* Панель деталей */}
      {selectedNode && (
        <div style={{
          position: 'absolute', bottom: 0, left: 0, right: 0, zIndex: 18,
          background: 'rgba(37, 37, 38, 0.98)', borderTop: '1px solid #444',
          padding: '12px 20px', maxHeight: '35vh', overflowY: 'auto',
          backdropFilter: 'blur(10px)'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '10px' }}>
            <span style={{ fontSize: '24px' }}>{typeIcons[selectedNode.type]}</span>
            <div style={{ flex: 1 }}>
              <div style={{ fontSize: '16px', fontWeight: 600, color: typeColors[selectedNode.type] }}>{selectedNode.label}</div>
              <div style={{ fontSize: '12px', color: '#888' }}>Тип: {selectedNode.type}</div>
            </div>
            <button onClick={() => expandNode(selectedNode.id)} style={actionBtnStyle} title="Раскрыть связанные">🔎 Раскрыть</button>
            <button onClick={() => { setSelectedNode(null); cyInstance.current?.elements().unselect(); }} style={actionBtnStyle}>✕</button>
          </div>
          
          {Object.keys(selectedNode.attrs).length > 0 && (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: '8px', fontSize: '13px' }}>
              {Object.entries(selectedNode.attrs).map(([key, value]) => (
                <div key={key} style={{ background: '#2d2d30', padding: '8px', borderRadius: '4px' }}>
                  <div style={{ color: '#888', fontSize: '11px', textTransform: 'uppercase' }}>{key}</div>
                  <div style={{ color: '#e0e0e0' }}>{Array.isArray(value) ? value.join(', ') : String(value)}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Контекстное меню */}
      {contextMenu && (
        <>
          <div onClick={() => setContextMenu(null)} style={{ position: 'fixed', inset: 0, zIndex: 40 }} />
          <div style={{
            position: 'fixed', left: contextMenu.x, top: contextMenu.y, zIndex: 50,
            background: '#2d2d30', border: '1px solid #444', borderRadius: '8px',
            padding: '6px 0', minWidth: '200px', boxShadow: '0 4px 20px rgba(0,0,0,0.5)'
          }}>
            <div style={{ padding: '6px 14px', fontSize: '11px', color: '#888', borderBottom: '1px solid #444' }}>
              Трансформы для: <b style={{ color: '#e0e0e0' }}>{cyInstance.current?.getElementById(contextMenu.nodeId).data('label')}</b>
            </div>
            {[
              { icon: '🔍', label: 'Whois Lookup' },
              { icon: '🛡️', label: 'Проверить CVE' },
              { icon: '🌐', label: 'Найти поддомены' },
              { icon: '📍', label: 'GeoIP' },
              { icon: '🔎', label: 'Раскрыть связанные' },
            ].map((item, i) => (
              <button
                key={i}
                onClick={() => {
                  if (item.label === 'Раскрыть связанные') expandNode(contextMenu.nodeId);
                  else alert(`Запуск: ${item.label}\n(Здесь будет вызов микросервиса)`);
                  setContextMenu(null);
                }}
                style={{
                  display: 'flex', alignItems: 'center', gap: '10px', width: '100%',
                  padding: '10px 14px', background: 'none', border: 'none', color: '#e0e0e0',
                  cursor: 'pointer', fontSize: '14px', textAlign: 'left'
                }}
                onMouseEnter={(e) => e.currentTarget.style.background = '#3e3e42'}
                onMouseLeave={(e) => e.currentTarget.style.background = 'none'}
              >
                <span>{item.icon}</span>
                <span>{item.label}</span>
              </button>
            ))}
          </div>
        </>
      )}

      {/* Боковое меню */}
      <div style={{
        position: 'absolute', top: 0, right: 0, width: '320px', maxWidth: '85vw', height: '100vh',
        background: '#252526', zIndex: 30,
        transform: isSidebarOpen ? 'translateX(0)' : 'translateX(100%)',
        transition: 'transform 0.3s cubic-bezier(0.4, 0, 0.2, 1)',
        boxShadow: isSidebarOpen ? '-4px 0 15px rgba(0,0,0,0.5)' : 'none',
        display: 'flex', flexDirection: 'column'
      }}>
        <div style={{ padding: '15px', borderBottom: '1px solid #333', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span style={{ fontWeight: 600, fontSize: '16px' }}>Микросервисы</span>
          <button onClick={() => setIsSidebarOpen(false)} style={{ background: 'none', border: 'none', color: '#e0e0e0', fontSize: '24px', cursor: 'pointer' }}>×</button>
        </div>
        <div style={{ flex: 1, overflowY: 'auto', padding: '10px' }}>
          {[
            { id: 'whois', name: 'Whois Lookup', icon: '🔍', desc: 'Регистрационные данные домена' },
            { id: 'cve', name: 'CVE Scanner', icon: '🛡️', desc: 'Проверка на известные уязвимости' },
            { id: 'subdomains', name: 'Subdomain Enum', icon: '🌐', desc: 'Поиск поддоменов' },
            { id: 'geo', name: 'GeoIP', icon: '📍', desc: 'Геолокация IP-адресов' },
            { id: 'breach', name: 'Breach Check', icon: '💀', desc: 'Проверка email в утечках' },
            { id: 'tech', name: 'Tech Stack', icon: '⚙️', desc: 'Определение технологий сайта' },
          ].map(s => (
            <button
              key={s.id}
              onClick={() => alert(`Микросервис "${s.name}" будет вызван для выбранного узла.\n(Пока это заглушка)`)}
              style={{
                width: '100%', padding: '12px', marginBottom: '8px',
                background: '#333', border: '1px solid #444', borderRadius: '6px',
                color: '#e0e0e0', cursor: 'pointer', textAlign: 'left',
                display: 'flex', alignItems: 'center', gap: '12px'
              }}
              onMouseEnter={(e) => e.currentTarget.style.background = '#3e3e42'}
              onMouseLeave={(e) => e.currentTarget.style.background = '#333'}
            >
              <span style={{ fontSize: '22px' }}>{s.icon}</span>
              <div>
                <div style={{ fontWeight: 500, fontSize: '14px' }}>{s.name}</div>
                <div style={{ fontSize: '12px', color: '#888' }}>{s.desc}</div>
              </div>
            </button>
          ))}
        </div>
      </div>

      {isSidebarOpen && (
        <div onClick={() => setIsSidebarOpen(false)} style={{ position: 'absolute', inset: 0, background: 'rgba(0,0,0,0.4)', zIndex: 25 }} />
      )}
    </div>
  );
}

const topBtnStyle: React.CSSProperties = {
  padding: '8px 12px', background: '#2d2d30', border: '1px solid #444',
  borderRadius: '6px', color: '#e0e0e0', cursor: 'pointer', fontSize: '14px'
};

const fabStyle: React.CSSProperties = {
  width: '44px', height: '44px', fontSize: '20px', fontWeight: 'bold',
  border: '1px solid #444', background: 'rgba(30, 30, 30, 0.9)', color: '#e0e0e0',
  borderRadius: '8px', cursor: 'pointer', display: 'flex', alignItems: 'center',
  justifyContent: 'center', boxShadow: '0 2px 8px rgba(0,0,0,0.3)'
};

const actionBtnStyle: React.CSSProperties = {
  padding: '8px 14px', background: '#3e3e42', border: '1px solid #555',
  borderRadius: '6px', color: '#e0e0e0', cursor: 'pointer', fontSize: '13px'
};

export default App;
