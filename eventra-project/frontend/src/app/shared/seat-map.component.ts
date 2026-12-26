import { Component, EventEmitter, Input, Output } from '@angular/core';
import { CommonModule } from '@angular/common';

@Component({
  selector: 'app-seat-map',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="theater-container">
      <div class="stage-wrapper">
        <div class="stage-platform">
          <span class="stage-icon">⚡</span>
          <span class="stage-text">MAIN CONCERT STAGE</span>
          <span class="stage-icon">⚡</span>
        </div>
        <div class="stage-direction">⬇ Audience Faces Stage ⬇</div>
      </div>

      <div class="auditorium">
        @for (r of rows; track r.row) {
          <div class="seat-row-group" [attr.data-tier]="r.tier">
            <div class="row-indicator left">
              <span class="row-letter">{{ r.row }}</span>
              <span class="tier-pill" [class]="r.tier.toLowerCase()">{{ r.tier }}</span>
            </div>

            <div class="seat-block left-block">
              @for (s of r.leftSeats; track s.label) {
                <button
                  type="button"
                  class="seat-btn"
                  [class]="s.tier.toLowerCase()"
                  [class.booked]="s.booked"
                  [class.locked]="s.locked && !s.booked"
                  [class.locked-me]="s.locked_by_me && !s.booked"
                  [class.selected]="selected.includes(s.label)"
                  [disabled]="s.booked || s.locked || readonly"
                  (click)="toggle.emit(s.label)"
                  [attr.aria-label]="'Seat ' + s.label + ', ' + s.tier + ', Rs.' + s.price"
                >
                  <span class="seat-num">{{ s.number }}</span>
                  <span class="tooltip">
                    <b>Seat {{ s.label }}</b><br>
                    <span>{{ s.tier }} Tier</span><br>
                    <span>₹{{ s.price }}</span>
                    @if (s.booked) { <br><span class="bad-text">Already Booked</span> }
                    @else if (s.locked) { <br><span class="warn-text">Held in Checkout</span> }
                    @else if (s.locked_by_me) { <br><span class="ok-text">Locked by You</span> }
                  </span>
                </button>
              }
            </div>

            <div class="aisle-spacer"><span>AISLE</span></div>

            <div class="seat-block right-block">
              @for (s of r.rightSeats; track s.label) {
                <button
                  type="button"
                  class="seat-btn"
                  [class]="s.tier.toLowerCase()"
                  [class.booked]="s.booked"
                  [class.locked]="s.locked && !s.booked"
                  [class.locked-me]="s.locked_by_me && !s.booked"
                  [class.selected]="selected.includes(s.label)"
                  [disabled]="s.booked || s.locked || readonly"
                  (click)="toggle.emit(s.label)"
                  [attr.aria-label]="'Seat ' + s.label + ', ' + s.tier + ', Rs.' + s.price"
                >
                  <span class="seat-num">{{ s.number }}</span>
                  <span class="tooltip">
                    <b>Seat {{ s.label }}</b><br>
                    <span>{{ s.tier }} Tier</span><br>
                    <span>₹{{ s.price }}</span>
                    @if (s.booked) { <br><span class="bad-text">Already Booked</span> }
                    @else if (s.locked) { <br><span class="warn-text">Held in Checkout</span> }
                    @else if (s.locked_by_me) { <br><span class="ok-text">Locked by You</span> }
                  </span>
                </button>
              }
            </div>

            <div class="row-indicator right">
              <span class="row-letter">{{ r.row }}</span>
            </div>
          </div>
        }
      </div>

      <div class="seat-legend">
        @for (t of legendTiers; track t.key) {
          <div class="legend-item">
            <span class="legend-box" [class]="t.key"></span>
            <span>{{ t.label }}</span>
          </div>
        }
        <div class="legend-item"><span class="legend-box selected"></span><span>Selected</span></div>
        <div class="legend-item"><span class="legend-box locked"></span><span>Locked</span></div>
        <div class="legend-item"><span class="legend-box booked"></span><span>Booked</span></div>
      </div>
    </div>
  `,
  styles: [`
    .theater-container {
      background: rgba(15, 12, 30, 0.04);
      border: 1px solid var(--bd);
      border-radius: 18px;
      padding: 24px 16px;
      margin: 16px 0;
      overflow-x: auto;
    }
    :host-context([data-theme='dark']) .theater-container { background: rgba(0, 0, 0, 0.25); }
    .stage-wrapper { text-align: center; margin-bottom: 24px; }
    .stage-platform {
      display: inline-flex; align-items: center; gap: 12px;
      background: linear-gradient(180deg, #374151 0%, #111827 100%);
      color: #f3f4f6; border: 2px solid #6d3df5;
      box-shadow: 0 0 25px rgba(109, 61, 245, 0.45);
      border-radius: 0 0 50px 50px; padding: 10px 48px;
      font-weight: 800; letter-spacing: 2px; font-size: 13.5px;
    }
    .stage-icon { color: #fbbf24; font-size: 16px; }
    .stage-direction { font-size: 11px; color: var(--mu); font-weight: 600; margin-top: 6px; text-transform: uppercase; }
    .auditorium { display: flex; flex-direction: column; gap: 9px; align-items: center; min-width: 580px; }
    .seat-row-group { display: flex; align-items: center; gap: 10px; width: 100%; justify-content: center; }
    .row-indicator { display: flex; align-items: center; gap: 6px; width: 92px; }
    .row-indicator.right { width: 25px; justify-content: flex-start; }
    .row-indicator.left { justify-content: flex-end; }
    .row-letter { font-weight: 800; font-size: 13px; color: var(--tx); width: 16px; text-align: center; }
    .tier-pill { font-size: 9px; font-weight: 700; padding: 1px 6px; border-radius: 4px; text-transform: uppercase; }
    .tier-pill.vip { background: rgba(245, 158, 11, 0.15); color: #d97706; border: 1px solid rgba(245, 158, 11, 0.3); }
    .tier-pill.platinum { background: rgba(168, 85, 247, 0.15); color: #7e22ce; border: 1px solid rgba(168, 85, 247, 0.3); }
    .tier-pill.gold { background: rgba(234, 179, 8, 0.18); color: #a16207; border: 1px solid rgba(234, 179, 8, 0.4); }
    .tier-pill.silver, .tier-pill.premium { background: rgba(59, 130, 246, 0.15); color: #2563eb; border: 1px solid rgba(59, 130, 246, 0.3); }
    .tier-pill.general, .tier-pill.regular { background: rgba(16, 185, 129, 0.15); color: #059669; border: 1px solid rgba(16, 185, 129, 0.3); }
    .seat-block { display: flex; gap: 6px; }
    .aisle-spacer { width: 36px; text-align: center; font-size: 9px; letter-spacing: 1px; color: var(--mu); font-weight: 700; opacity: 0.6; }
    .seat-btn {
      width: 34px; height: 32px; border-radius: 7px 7px 4px 4px; border: 1px solid transparent;
      display: flex; align-items: center; justify-content: center; cursor: pointer; position: relative;
      font-weight: 700; font-size: 11px; transition: all 0.15s ease;
    }
    .seat-btn:hover:not(:disabled) { transform: scale(1.16); z-index: 10; }
    .seat-btn.vip { background: #fef3c7; border-color: #f59e0b; color: #92400e; }
    .seat-btn.platinum { background: #f3e8ff; border-color: #a855f7; color: #6b21a8; }
    .seat-btn.gold { background: #fef9c3; border-color: #eab308; color: #854d0e; }
    .seat-btn.silver, .seat-btn.premium { background: #e0f2fe; border-color: #38bdf8; color: #0369a1; }
    .seat-btn.general, .seat-btn.regular { background: #d1fae5; border-color: #34d399; color: #065f46; }
    .seat-btn.selected {
      background: #6d3df5 !important; border-color: #4f1fc0 !important; color: #ffffff !important;
      transform: scale(1.12); box-shadow: 0 0 12px rgba(109, 61, 245, 0.7) !important;
    }
    .seat-btn.locked {
      background: #fed7aa !important; border-color: #f97316 !important; color: #9a3412 !important;
      cursor: not-allowed; opacity: 0.85;
    }
    .seat-btn.booked {
      background: #94a3b8 !important; border-color: #64748b !important; color: #e2e8f0 !important;
      cursor: not-allowed; opacity: 0.55;
    }
    .tooltip {
      visibility: hidden; position: absolute; bottom: 125%; left: 50%; transform: translateX(-50%);
      background: #111827; color: #f9fafb; padding: 6px 10px; border-radius: 6px; font-size: 11px;
      white-space: nowrap; z-index: 30; pointer-events: none; line-height: 1.3; opacity: 0; transition: opacity 0.2s;
    }
    .seat-btn:hover .tooltip { visibility: visible; opacity: 1; }
    .bad-text { color: #f87171; font-weight: 600; }
    .warn-text { color: #fb923c; font-weight: 600; }
    .ok-text { color: #34d399; font-weight: 600; }
    .seat-legend {
      display: flex; justify-content: center; gap: 14px; flex-wrap: wrap;
      margin-top: 20px; padding-top: 14px; border-top: 1px dashed var(--bd); font-size: 12px;
    }
    .legend-item { display: flex; align-items: center; gap: 6px; }
    .legend-box { width: 15px; height: 15px; border-radius: 4px; }
    .legend-box.vip { background: #fef3c7; border: 1px solid #f59e0b; }
    .legend-box.platinum { background: #f3e8ff; border: 1px solid #a855f7; }
    .legend-box.gold { background: #fef9c3; border: 1px solid #eab308; }
    .legend-box.silver, .legend-box.premium { background: #e0f2fe; border: 1px solid #38bdf8; }
    .legend-box.general, .legend-box.regular { background: #d1fae5; border: 1px solid #34d399; }
    .legend-box.selected { background: #6d3df5; border: 1px solid #4f1fc0; }
    .legend-box.locked { background: #fed7aa; border: 1px solid #f97316; }
    .legend-box.booked { background: #94a3b8; border: 1px solid #64748b; }
  `]
})
export class SeatMapComponent {
  @Input() seats: any[] = [];
  @Input() selected: string[] = [];
  @Input() readonly = false;
  @Output() toggle = new EventEmitter<string>();

  get rows() {
    const m = new Map<string, any[]>();
    for (const s of this.seats) {
      if (!m.has(s.row)) m.set(s.row, []);
      m.get(s.row)!.push(s);
    }
    return [...m].map(([row, seatList]) => {
      const sorted = [...seatList].sort((a, b) => a.number - b.number);
      return {
        row,
        tier: sorted[0]?.tier || 'General',
        seats: sorted,
        leftSeats: sorted.filter(s => s.number <= 5),
        rightSeats: sorted.filter(s => s.number > 5),
      };
    });
  }

  get legendTiers() {
    const tiers = new Set(this.seats.map(s => String(s.tier || '').toLowerCase()));
    if (tiers.has('platinum') || tiers.has('gold') || tiers.has('general')) {
      return [
        { key: 'vip', label: 'VIP (A)' },
        { key: 'platinum', label: 'Platinum (B)' },
        { key: 'gold', label: 'Gold (C)' },
        { key: 'silver', label: 'Silver (D–E)' },
        { key: 'general', label: 'General (F–H)' },
      ];
    }
    return [
      { key: 'vip', label: 'VIP (A–B)' },
      { key: 'premium', label: 'Premium (C–D)' },
      { key: 'regular', label: 'Regular (E–H)' },
    ];
  }
}
