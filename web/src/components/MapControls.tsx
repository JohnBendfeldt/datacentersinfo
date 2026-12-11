import { useEffect, useRef, useState } from 'react';
import {
  Check,
  Compass,
  Flame,
  Globe2,
  Layers,
  MapPin,
  Minus,
  Moon,
  Plus,
  RotateCcw,
  Share2,
  Sun,
} from 'lucide-react';
import type { BasemapTheme, MapMode, MobileSheetState } from '../types';
import { REGION_CAMERAS, type RegionCamera } from '../utils/geo';

interface MapControlsProps {
  mapMode: MapMode;
  onChangeMapMode: (mode: MapMode) => void;
  showActions: boolean;
  onToggleActions: () => void;
  showWaterStress: boolean;
  onToggleWaterStress: () => void;
  showGridCorridors: boolean;
  onToggleGridCorridors: () => void;
  basemap: BasemapTheme;
  onChangeBasemap: (theme: BasemapTheme) => void;
  onZoomIn: () => void;
  onZoomOut: () => void;
  onResetView: () => void;
  onJumpRegion: (camera: RegionCamera) => void;
  onCopyShareLink: () => Promise<boolean>;
  visibleCount: number;
  avgCri: number;
  resistantCount: number;
  welcomingCount: number;
  drawerOpen: boolean;
  mobileSheetState: MobileSheetState;
}

export function MapControls({
  mapMode,
  onChangeMapMode,
  showActions,
  onToggleActions,
  showWaterStress,
  onToggleWaterStress,
  showGridCorridors,
  onToggleGridCorridors,
  basemap,
  onChangeBasemap,
  onZoomIn,
  onZoomOut,
  onResetView,
  onJumpRegion,
  onCopyShareLink,
  visibleCount,
  avgCri,
  resistantCount,
  welcomingCount,
  drawerOpen,
  mobileSheetState,
}: MapControlsProps) {
  const isHeat = mapMode !== 'markers';
  const [layersOpen, setLayersOpen] = useState(false);
  const [copiedLink, setCopiedLink] = useState(false);
  const layersWrapRef = useRef<HTMLDivElement | null>(null);

  const activeOverlays =
    (showActions ? 1 : 0) + (showWaterStress ? 1 : 0) + (showGridCorridors ? 1 : 0);

  useEffect(() => {
    if (!layersOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (layersWrapRef.current && !layersWrapRef.current.contains(e.target as Node)) {
        setLayersOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, [layersOpen]);

  const handleShare = async () => {
    const ok = await onCopyShareLink();
    if (ok) {
      setCopiedLink(true);
      setTimeout(() => setCopiedLink(false), 2000);
    }
  };

  return (
    <>
      <div className={`map-controls-bar ${drawerOpen ? 'drawer-open' : ''}`}>
        <div className="map-controls-row">
          <div className="segmented-control map-mode-control" role="group" aria-label="Map visualization mode">
            <button
              id="btn-mode-markers"
              type="button"
              className={`seg-btn ${mapMode === 'markers' ? 'active' : ''}`}
              onClick={() => onChangeMapMode('markers')}
            >
              <MapPin size={14} />
              <span>Markers</span>
            </button>
            <button
              id="btn-mode-heatmap"
              type="button"
              className={`seg-btn ${isHeat ? 'active' : ''}`}
              onClick={() =>
                onChangeMapMode(isHeat ? mapMode : 'heatmap_diverging')
              }
            >
              <Flame size={14} />
              <span>Heat Map</span>
            </button>
          </div>

          <div className="map-controls-utils">
            {/* Unified Physical & Civic Overlay Layers Popover */}
            <div className="layers-wrap" ref={layersWrapRef}>
              <button
                id="btn-toggle-layers"
                type="button"
                className={`toggle-chip ${activeOverlays > 0 ? 'active' : ''}`}
                onClick={() => setLayersOpen((o) => !o)}
                aria-expanded={layersOpen}
                aria-label="Map overlay layers"
                title="Toggle Civic Actions, Water Stress Basins, and Grid Bottleneck Corridors"
              >
                <Layers size={14} />
                <span className="ctrl-label">Layers</span>
                {activeOverlays > 0 && <span className="layers-badge">{activeOverlays}</span>}
              </button>

              {layersOpen && (
                <div className="layers-popover" role="menu" aria-label="Map overlay layers" id="layers-popover-menu">
                  <div className="layers-popover-title">Context Overlays</div>
                  <button
                    id="btn-toggle-actions"
                    type="button"
                    className={`layer-toggle-row ${showActions ? 'active' : ''}`}
                    onClick={onToggleActions}
                  >
                    <span className="layer-swatch" style={{ background: '#B91C1C', borderRadius: '50%' }} />
                    <div>
                      <div className="layer-toggle-label">Civic Actions &amp; Moratoriums</div>
                      <div className="layer-toggle-sub">1,520+ local votes, pauses, lawsuits &amp; protests</div>
                    </div>
                  </button>
                  <button
                    id="btn-toggle-water"
                    type="button"
                    className={`layer-toggle-row ${showWaterStress ? 'active' : ''}`}
                    onClick={onToggleWaterStress}
                  >
                    <span className="layer-swatch" style={{ background: '#0284C7' }} />
                    <div>
                      <div className="layer-toggle-label">Water Stress Basins</div>
                      <div className="layer-toggle-sub">WRI Aqueduct 4.0 high &amp; extreme stress basins</div>
                    </div>
                  </button>
                  <button
                    id="btn-toggle-grid"
                    type="button"
                    className={`layer-toggle-row ${showGridCorridors ? 'active' : ''}`}
                    onClick={onToggleGridCorridors}
                  >
                    <span className="layer-swatch" style={{ background: '#D97706' }} />
                    <div>
                      <div className="layer-toggle-label">Grid Bottleneck Zones</div>
                      <div className="layer-toggle-sub">PJM, ERCOT, EirGrid, TenneT, KEPCO &amp; TEPCO queues</div>
                    </div>
                  </button>
                </div>
              )}
            </div>

            <button
              id="btn-share-view"
              type="button"
              className="toggle-chip"
              onClick={handleShare}
              title="Copy direct shareable link to this map view"
              aria-label="Share current map view"
            >
              {copiedLink ? <Check size={14} style={{ color: 'var(--wel-strong)' }} /> : <Share2 size={14} />}
              <span className="ctrl-label">{copiedLink ? 'Copied' : 'Share'}</span>
            </button>

            <div className="segmented-control map-theme-control" role="group" aria-label="Map theme">
            <button
              id="btn-theme-light"
              type="button"
              className={`seg-btn ${basemap === 'light' ? 'active' : ''}`}
              onClick={() => onChangeBasemap('light')}
              title="Light Editorial"
              aria-label="Light Editorial basemap"
            >
              <Sun size={14} />
            </button>
            <button
              id="btn-theme-voyager"
              type="button"
              className={`seg-btn ${basemap === 'voyager' ? 'active' : ''}`}
              onClick={() => onChangeBasemap('voyager')}
              title="Voyager Terrain"
              aria-label="Voyager basemap"
            >
              <Compass size={14} />
            </button>
            <button
              id="btn-theme-dark"
              type="button"
              className={`seg-btn ${basemap === 'dark' ? 'active' : ''}`}
              onClick={() => onChangeBasemap('dark')}
              title="Dark Slate"
              aria-label="Dark Slate basemap"
            >
              <Moon size={14} />
            </button>
          </div>
          </div>
        </div>

        {/* Continent & World Camera Quick-Jump Strip */}
        <div className="region-jump-bar" role="group" aria-label="Jump to world region">
          <Globe2 size={12} style={{ marginLeft: 5, marginRight: 2, color: 'var(--ink-muted)', flexShrink: 0 }} />
          {REGION_CAMERAS.map((cam) => (
            <button
              key={cam.id}
              id={`btn-region-${cam.id}`}
              type="button"
              className="region-jump-btn"
              onClick={() => onJumpRegion(cam)}
            >
              {cam.label}
            </button>
          ))}
        </div>

        {isHeat && (
          <div className="heatmap-subbar" role="group" aria-label="Heat map spectrum">
            <button
              id="btn-heat-diverging"
              type="button"
              className={`sub-pill ${mapMode === 'heatmap_diverging' ? 'active' : ''}`}
              onClick={() => onChangeMapMode('heatmap_diverging')}
            >
              Resistant vs. Welcoming
            </button>
            <button
              id="btn-heat-resistance"
              type="button"
              className={`sub-pill ${mapMode === 'heatmap_resistance' ? 'active' : ''}`}
              onClick={() => onChangeMapMode('heatmap_resistance')}
            >
              Resistant Only
            </button>
            <button
              id="btn-heat-welcoming"
              type="button"
              className={`sub-pill ${mapMode === 'heatmap_welcoming' ? 'active' : ''}`}
              onClick={() => onChangeMapMode('heatmap_welcoming')}
            >
              Welcoming Only
            </button>
            <button
              id="btn-heat-density"
              type="button"
              className={`sub-pill ${mapMode === 'heatmap_density' ? 'active' : ''}`}
              onClick={() => onChangeMapMode('heatmap_density')}
            >
              Density
            </button>
          </div>
        )}

        {/* Prominent Floating Zoom & Reset Navigation Dock */}
        <div className="map-nav-dock" role="group" aria-label="Map zoom and navigation controls">
          <button
            id="btn-zoom-in"
            type="button"
            className="nav-dock-btn"
            onClick={onZoomIn}
            title="Zoom in (+)"
            aria-label="Zoom in"
          >
            <Plus size={17} strokeWidth={2.2} />
          </button>
          <div className="nav-dock-divider" />
          <button
            id="btn-zoom-out"
            type="button"
            className="nav-dock-btn"
            onClick={onZoomOut}
            title="Zoom out (−)"
            aria-label="Zoom out"
          >
            <Minus size={17} strokeWidth={2.2} />
          </button>
          <div className="nav-dock-divider" />
          <button
            id="btn-reset-view"
            type="button"
            className="nav-dock-btn"
            onClick={onResetView}
            title="Reset map to full global view"
            aria-label="Reset map to full global view"
          >
            <RotateCcw size={15} strokeWidth={2} />
          </button>
        </div>
      </div>

      {!drawerOpen && (
        <>
          <aside className="map-legend" aria-label="Community Reception Index legend">
            <div className="legend-header">
              <span className="legend-title">Community Reception Index</span>
              <span style={{ fontFamily: 'var(--font-mono)', fontSize: '11px', color: 'var(--ink-muted)' }}>
                Avg {avgCri.toFixed(1)}
              </span>
            </div>
            <div className="legend-spectrum" />
            <div className="legend-labels">
              <span>0 Resistant</span>
              <span>50 Mixed</span>
              <span>100 Welcoming</span>
            </div>
            <div className="legend-stats">
              <div className="legend-stat">
                <span className="legend-stat-val">{visibleCount.toLocaleString()}</span>
                <span className="legend-stat-lbl">In view</span>
              </div>
              <div className="legend-stat">
                <span className="legend-stat-val" style={{ color: 'var(--res-strong)' }}>
                  {resistantCount.toLocaleString()}
                </span>
                <span className="legend-stat-lbl">Resistant</span>
              </div>
              <div className="legend-stat">
                <span className="legend-stat-val" style={{ color: 'var(--wel-strong)' }}>
                  {welcomingCount.toLocaleString()}
                </span>
                <span className="legend-stat-lbl">Welcoming</span>
              </div>
            </div>
          </aside>

          {mobileSheetState !== 'full' && (
            <div
              className={`map-legend-mobile sheet-${mobileSheetState}`}
              aria-label="Community Reception Index color scale"
            >
              <span className="legend-mobile-end" style={{ color: 'var(--res-strong)' }}>
                Resistant
              </span>
              <span className="legend-mobile-bar" />
              <span className="legend-mobile-end" style={{ color: 'var(--wel-strong)' }}>
                Welcoming
              </span>
            </div>
          )}
        </>
      )}
    </>
  );
}
