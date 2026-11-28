import { Compass, Flame, Globe2, Layers, MapPin, Minus, Moon, Plus, RotateCcw, Sun } from 'lucide-react';
import type { BasemapTheme, MapMode } from '../types';
import { REGION_CAMERAS, type RegionCamera } from '../utils/geo';

interface MapControlsProps {
  mapMode: MapMode;
  onChangeMapMode: (mode: MapMode) => void;
  showActions: boolean;
  onToggleActions: () => void;
  basemap: BasemapTheme;
  onChangeBasemap: (theme: BasemapTheme) => void;
  onZoomIn: () => void;
  onZoomOut: () => void;
  onResetView: () => void;
  onJumpRegion: (camera: RegionCamera) => void;
  visibleCount: number;
  avgCri: number;
  resistantCount: number;
  welcomingCount: number;
  drawerOpen: boolean;
}

export function MapControls({
  mapMode,
  onChangeMapMode,
  showActions,
  onToggleActions,
  basemap,
  onChangeBasemap,
  onZoomIn,
  onZoomOut,
  onResetView,
  onJumpRegion,
  visibleCount,
  avgCri,
  resistantCount,
  welcomingCount,
  drawerOpen,
}: MapControlsProps) {
  const isHeat = mapMode !== 'markers';

  return (
    <>
      <div
        className="map-controls-bar"
        style={drawerOpen ? { right: 'calc(var(--drawer-width) + 26px)' } : undefined}
      >
        <div className="map-controls-row">
          <div className="segmented-control" role="group" aria-label="Map visualization mode">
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

          <button
            id="btn-toggle-actions"
            type="button"
            className={`toggle-chip ${showActions ? 'active' : ''}`}
            onClick={onToggleActions}
            title="Overlay global & U.S. moratoriums, zoning fights & lawsuits"
          >
            <Layers size={14} />
            <span>Civic Actions</span>
          </button>

          <div className="segmented-control" role="group" aria-label="Map theme">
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

        {/* Continent & World Camera Quick-Jump Strip */}
        <div className="region-jump-bar" role="group" aria-label="Jump to world region">
          <Globe2 size={12} style={{ marginLeft: 5, marginRight: 2, color: 'var(--ink-muted)' }} />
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
              Resistance vs. Welcoming
            </button>
            <button
              id="btn-heat-resistance"
              type="button"
              className={`sub-pill ${mapMode === 'heatmap_resistance' ? 'active' : ''}`}
              onClick={() => onChangeMapMode('heatmap_resistance')}
            >
              Resistance Only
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
      )}
    </>
  );
}
