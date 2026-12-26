import { Component, OnInit, OnDestroy, signal } from '@angular/core';
import { CommonModule, DatePipe, CurrencyPipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { DomSanitizer, SafeResourceUrl } from '@angular/platform-browser';
import { ApiService } from '../core/api.service';
import { AuthService } from '../core/auth.service';
import { EMOJI, MULT, img } from '../config';
import { SeatMapComponent } from '../shared/seat-map.component';
import { EventCardComponent } from '../shared/event-card.component';

declare global {
  interface Window { Razorpay?: any; }
}

const ARTIST_EMOJIS: Record<string, string> = {
  'Aria Menon': '🎸', 'The Midnight Raagas': '🥁', 'DJ Kairo': '🎧',
  'Vikram Nair': '🎙', 'Sufi Sangam': '🪕',
};
const VENUE_COLORS: Record<string, string> = {
  'Marine Arena': '#0ea5e9', 'Skyline Auditorium': '#8b5cf6',
  'Harbour Dome': '#f97316', 'Capital Hall': '#10b981',
};

@Component({
  selector: 'app-event-detail',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, DatePipe, CurrencyPipe, SeatMapComponent, EventCardComponent],
  template: `
    @if (loading()) {
      <div class="state-banner" style="margin-top:20px"><div class="icon">⏳</div>Loading event details…</div>
    }

    @if (loadError()) {
      <div class="state-banner bad" style="margin-top:20px">
        <div class="icon">❌</div>
        {{ loadError() }}
        <br><button (click)="retry()" style="margin-top:10px">Retry</button>
      </div>
    }

    @if (e(); as ev) {
      <button id="ev-back" (click)="goBack()" style="margin-top:16px">← Back</button>

      <div class="card" style="margin-top:12px">
        <div class="poster" style="height:200px;border-radius:14px;font-size:64px" [style.background]="posterBg(ev)">
          @if (!ev.poster_url) { {{ emoji[ev.category] || '🎫' }} }
          @if (ev.poster_url) {
            <img [src]="imgUrl(ev.poster_url)" alt="poster"
                 style="width:100%;height:100%;object-fit:cover;border-radius:14px;position:absolute;top:0;left:0">
          }
        </div>
        <h1 style="margin-top:14px">
          {{ ev.title }}
          @if (ev.is_demo) { <span class="demo-badge" style="margin-left:8px">DEMO EVENT</span> }
        </h1>
        <div class="row" style="flex-wrap:wrap;gap:10px;margin:10px 0">
          <span class="tag">{{ ev.category }}</span>
          @if (ev.genre) { <span class="tag">{{ ev.genre }}</span> }
          @if (ev.language) { <span class="tag">🗣 {{ ev.language }}</span> }
          @if (ev.trending) { <span class="tag" style="background:rgba(245,158,11,0.15);color:#d97706">🔥 Trending</span> }
          <span class="tag" [style.color]="ev.booking_status === 'Sold Out' ? '#dc2626' : '#059669'">
            {{ ev.booking_status || 'Open' }} · {{ ev.available_seats ?? ev.capacity }} / {{ ev.capacity }} seats available
          </span>
          <span>📅 {{ ev.starts_at | date: 'EEE, d MMM y · h:mm a' }}</span>
          <span>📍 <a [routerLink]="['/venues', ev.venue?.id]">{{ ev.venue?.name }}</a>, {{ ev.city }}</span>
          @if (ev.rating) { <span>⭐ {{ ev.rating }}</span> }
          <button id="ev-fav" (click)="toggleFav()" [class.p]="ev.saved">
            {{ ev.saved ? '❤️ Saved' : '🤍 Save' }}
          </button>
        </div>
        @if (ev.description) {
          <p style="color:var(--mu);margin-top:8px">{{ ev.description }}</p>
        }
      </div>

      <h2>🎶 Line-up · {{ ev.artists?.length || 0 }} artist{{ ev.artists?.length === 1 ? '' : 's' }}</h2>
      @if (!ev.artists?.length) {
        <p class="mu">Line-up to be announced.</p>
      } @else {
        <div class="grid">
          @for (a of ev.artists; track a.id) {
            <a class="card ev" [routerLink]="['/artists', a.id]" style="text-align:center">
              <div style="font-size:36px;margin-bottom:6px">{{ artistEmoji(a.name) }}</div>
              <b>{{ a.name }}</b>
              <div class="mu">{{ a.genre }}</div>
              @if (isFollowing(a.id)) {
                <span class="tag" style="margin-top:6px">Following</span>
              }
            </a>
          }
        </div>
      }

      @if (ev.venue) {
        <h2>📍 Venue</h2>
        <div class="card">
          <div class="row" style="justify-content:space-between;margin-bottom:8px">
            <b>{{ ev.venue.name }} · {{ ev.venue.city }}</b>
            <a [href]="mapDirectionsUrl(ev)" target="_blank" rel="noopener">Open in Google Maps ↗</a>
          </div>
          <div class="mu" style="margin-bottom:10px">
            📍 {{ ev.venue.address || ev.venue.city }}
            @if (ev.venue.capacity) { · Capacity: {{ ev.venue.capacity }} }
            @if (ev.venue.facilities?.length) {
              · @for (f of ev.venue.facilities; track f) { <span class="tag">{{ f }}</span> }
            }
          </div>
          @if (mapEmbedUrl(ev); as url) {
            <iframe [src]="url" style="width:100%;height:220px;border:1.5px solid var(--bd);border-radius:12px"
                    loading="lazy" title="Venue map"></iframe>
          }
        </div>
      }

      @if (isPast(ev)) {
        <div class="card mu" style="margin-top:20px;text-align:center;padding:24px">🎟 This event has ended.</div>
      } @else if (ev.booking_status === 'Sold Out') {
        <h2>⏳ Sold Out — Waiting List</h2>
        <div class="card">
          <p class="mu">All seats are currently booked. Join the waiting list to be notified if tickets become available.</p>
          <div class="row" style="gap:10px">
            <select [(ngModel)]="waitTier">
              @for (t of tierList(ev); track t.name) {
                <option [value]="t.name">{{ t.name }} – {{ t.price | currency:'INR':'symbol':'1.0-0' }}</option>
              }
            </select>
            <input type="number" min="1" max="10" [(ngModel)]="qty" style="width:70px">
            <button class="p" (click)="joinWaitlist(ev)">Join Waiting List</button>
          </div>
          @if (waitMsg()) { <p class="ok" style="margin-top:10px">{{ waitMsg() }}</p> }
          @if (waitErr()) { <p class="bad" style="margin-top:10px">{{ waitErr() }}</p> }
        </div>
      } @else {
        <h2>🎫 Book Tickets</h2>
        <div class="card">
          <div class="row" style="justify-content:space-between;margin-bottom:16px">
            <div class="row">
              <button id="mode-quick" [class.on]="mode() === 'quick'" (click)="setMode('quick')">⚡ Quick book</button>
              <button id="mode-seat" [class.on]="mode() === 'seat'" (click)="setMode('seat')">💺 Pick seats</button>
            </div>
            <span class="mu" style="font-size:12px">🟢 Live seat sync active</span>
          </div>

          @if (mode() === 'quick') {
            <div class="row">
              <select id="cat" [(ngModel)]="category">
                @for (t of tierList(ev); track t.name) {
                  <option [value]="t.name">
                    {{ t.name }} – {{ t.price | currency:'INR':'symbol':'1.0-0' }} ({{ t.available }} left)
                  </option>
                }
              </select>
              <input id="qty" type="number" min="1" max="10" [(ngModel)]="qty" style="width:70px">
            </div>
          } @else {
            <app-seat-map
              [seats]="seats()"
              [selected]="sel()"
              (toggle)="pick($event)"
            />
          }

          <!-- Coupon Bar -->
          <div class="row" style="margin-top:14px;gap:8px">
            <input
              id="coupon-code"
              placeholder="Discount coupon (e.g. EVENTRA10)"
              [(ngModel)]="couponInput"
              style="width:230px;text-transform:uppercase"
            >
            <button id="coupon-apply" type="button" (click)="applyCoupon(ev)">Apply coupon</button>
            @if (appliedCoupon()) {
              <span class="ok" style="font-size:13px">
                ✓ {{ appliedCoupon()!.code }} (-{{ appliedCoupon()!.discount_amount | currency:'INR':'symbol':'1.0-0' }})
              </span>
              <button type="button" (click)="clearCoupon()" style="font-size:12px">Remove</button>
            }
            @if (couponError()) { <span class="bad" style="font-size:13px">{{ couponError() }}</span> }
          </div>

          <div style="margin-top:18px;padding-top:14px;border-top:1px solid var(--bd)">
            <h3 id="sum" style="color:var(--ac);margin-bottom:6px">{{ summaryText(ev) }}</h3>
            @if (appliedCoupon()) {
              <div class="ok" style="margin-bottom:10px;font-weight:700">
                Final payable after discount: {{ finalTotal(ev) | currency:'INR':'symbol':'1.0-0' }}
              </div>
            }
            @if (lockError()) { <p class="bad">{{ lockError() }}</p> }
            <button id="bk-proceed" class="p" [disabled]="!canProceed() || busy()" (click)="checkout(ev)">
              {{ busy() ? 'Securing seats…' : 'Proceed to payment' }}
            </button>
          </div>
        </div>
      }

      @if (similar().length > 0) {
        <h2>🎵 Similar Concerts</h2>
        <div class="grid">
          @for (s of similar(); track s.id) {
            <app-event-card [e]="s" />
          }
        </div>
      }

      <h2>⭐ Reviews {{ ev.rating ? '· ' + ev.rating + ' avg' : '' }}</h2>
      @if (loadingReviews()) {
        <p class="mu">Loading reviews…</p>
      } @else {
        @for (r of reviews(); track r.id) {
          <div class="card" style="margin-bottom:10px">
            <div class="row" style="justify-content:space-between">
              <b>{{ r.user }}</b>
              <span class="tag">★ {{ r.overall }}</span>
            </div>
            <div class="mu" style="margin:4px 0">
              Organisation {{ r.organisation }}/5 · Venue {{ r.venue_rating }}/5 · Sound {{ r.sound }}/5
            </div>
            <p style="margin:6px 0 0">{{ r.comment }}</p>
          </div>
        }
        @if (!reviews().length) { <p class="mu">No reviews yet.</p> }

        @if (canReview()) {
          <div class="card" style="margin-top:14px">
            <b>Write a review</b>
            <p class="mu">You attended this event — share your experience.</p>
            <div class="row" style="margin:10px 0;flex-wrap:wrap;gap:12px">
              <label>Organisation <input id="rv-org" type="number" min="1" max="5" [(ngModel)]="rv.organisation" style="width:64px"></label>
              <label>Venue <input id="rv-venue" type="number" min="1" max="5" [(ngModel)]="rv.venue_rating" style="width:64px"></label>
              <label>Sound <input id="rv-sound" type="number" min="1" max="5" [(ngModel)]="rv.sound" style="width:64px"></label>
            </div>
            <textarea id="rv-comment" rows="3" style="width:100%;margin-bottom:8px"
                      placeholder="What did you think?" [(ngModel)]="rv.comment"></textarea>
            <button id="rv-submit" class="p" (click)="addReview()">Submit review</button>
          </div>
        } @else {
          <p class="mu" style="font-size:13px">Only users with a completed booking can review this event.</p>
        }
      }

      <!-- Razorpay Test / Sandbox Checkout Modal -->
      @if (pendingOrder(); as ord) {
        <div class="modal">
          <div class="card" style="width:min(420px,100%)">
            <h3>💳 Secure Checkout</h3>
            <div style="background:rgba(109,61,245,0.06);border-radius:10px;padding:12px;margin-bottom:14px">
              <b>{{ ev.title }}</b><br>
              <span class="mu">Order: {{ ord.order_id }} · Booking: {{ ord.booking.code }}</span><br>
              <b style="color:var(--ac)">Payable: {{ ord.booking.total | currency:'INR':'symbol':'1.0-0' }}</b>
              @if (ord.booking.discount_amount > 0) {
                <span class="ok" style="margin-left:8px;font-size:12px">(Saved ₹{{ ord.booking.discount_amount }})</span>
              }
            </div>
            <p class="mu" style="font-size:13px;margin-bottom:12px">
              Seats / inventory are temporarily locked for you. Confirm payment in Razorpay Test Sandbox to issue your QR ticket.
            </p>
            @if (payError()) { <p class="bad" style="margin:6px 0">❌ {{ payError() }}</p> }
            <div class="row" style="margin-top:10px">
              <button id="pay-confirm" class="p" [disabled]="busy()" (click)="completeSandboxPayment(ord)" style="flex:1">
                {{ busy() ? 'Verifying…' : 'Complete Test Payment' }}
              </button>
              <button id="pay-fail" (click)="simulatePaymentFailure(ord)" style="font-size:12px">Simulate Failure</button>
              <button id="pay-cancel" (click)="cancelPaymentModal(ord)">Cancel</button>
            </div>
          </div>
        </div>
      }
    }
  `,
})
export class EventDetailComponent implements OnInit, OnDestroy {
  e = signal<any>(null);
  seats = signal<any[]>([]);
  sel = signal<string[]>([]);
  reviews = signal<any[]>([]);
  similar = signal<any[]>([]);
  canReview = signal(false);
  followingIds = signal<number[]>([]);
  loading = signal(false);
  loadError = signal('');
  loadingReviews = signal(true);
  pendingOrder = signal<any>(null);
  payError = signal('');
  lockError = signal('');
  busy = signal(false);

  couponInput = '';
  appliedCoupon = signal<any>(null);
  couponError = signal('');

  waitTier = 'General';
  waitMsg = signal('');
  waitErr = signal('');

  mode = signal<'quick' | 'seat'>('quick');
  category = 'General';
  qty = 1;
  eventId = 0;

  emoji = EMOJI;
  img = img;
  card = {};
  rv = { organisation: 5, venue_rating: 5, sound: 5, comment: '' };
  private pollTimer: any;

  constructor(
    private route: ActivatedRoute,
    private router: Router,
    private api: ApiService,
    private auth: AuthService,
    private sanitizer: DomSanitizer,
  ) {}

  ngOnInit() {
    this.route.paramMap.subscribe(p => {
      const id = +(p.get('id') ?? 0);
      if (id) {
        this.eventId = id;
        this.load(id);
        this.startPolling(id);
      }
    });
  }

  ngOnDestroy() {
    clearInterval(this.pollTimer);
    if (this.eventId && this.auth.user() && !this.auth.isDemo()) {
      this.api.delete(`/events/${this.eventId}/seats/lock`).subscribe({ error: () => {} });
    }
  }

  startPolling(id: number) {
    clearInterval(this.pollTimer);
    this.pollTimer = setInterval(() => {
      if (this.eventId === id && !this.isPast(this.e())) {
        this.loadSeats(id);
      }
    }, 5000);
  }

  load(id: number) {
    this.loading.set(true);
    this.loadError.set('');
    this.e.set(null);

    this.api.get('/events/' + id).subscribe({
      next: (ev: any) => {
        this.e.set(ev);
        const tiers = this.tierList(ev);
        if (tiers.length) {
          this.category = tiers[0].name;
          this.waitTier = tiers[0].name;
        }
        this.loading.set(false);
      },
      error: () => {
        this.loading.set(false);
        this.loadError.set('Failed to load event. Please check your connection and retry.');
      }
    });

    this.loadSeats(id);

    this.api.get(`/events/${id}/similar`).subscribe({
      next: (s: any) => this.similar.set(Array.isArray(s) ? s : []),
      error: () => {}
    });

    this.loadingReviews.set(true);
    this.api.get('/events/' + id + '/reviews').subscribe({
      next: (r: any) => {
        this.reviews.set(r.reviews || []);
        this.canReview.set(r.can_review ?? false);
        this.loadingReviews.set(false);
      },
      error: () => { this.reviews.set([]); this.canReview.set(false); this.loadingReviews.set(false); }
    });

    if (this.auth.user()) {
      this.api.get('/favorites').subscribe({
        next: (r: any) => this.followingIds.set(r.following || []),
        error: () => {}
      });
    }
  }

  tierList(ev: any): any[] {
    if (ev?.tiers?.length) return ev.tiers;
    return [
      { name: 'Regular', price: Math.round((ev?.base_price || 0) * 1), available: ev?.available_seats ?? 0 },
      { name: 'Premium', price: Math.round((ev?.base_price || 0) * 1.8), available: ev?.available_seats ?? 0 },
      { name: 'VIP', price: Math.round((ev?.base_price || 0) * 3), available: ev?.available_seats ?? 0 },
    ];
  }

  isFollowing(aid: number): boolean { return this.followingIds().includes(aid); }
  retry() { if (this.eventId) this.load(this.eventId); }

  loadSeats(id: number) {
    this.api.get('/events/' + id + '/seats').subscribe({
      next: (s: any) => {
        const list = Array.isArray(s) ? s : [];
        this.seats.set(list);
        // Deselect any seat that became booked or locked by someone else
        const unavailable = new Set(list.filter(x => x.booked || x.locked).map(x => x.label));
        if (this.sel().some(lbl => unavailable.has(lbl))) {
          this.sel.set(this.sel().filter(lbl => !unavailable.has(lbl)));
        }
      },
      error: () => {}
    });
  }

  goBack() { window.history.back(); }
  isPast(ev: any): boolean { return ev ? new Date(ev.starts_at) < new Date() : false; }

  setMode(m: 'quick' | 'seat') {
    this.mode.set(m);
    this.sel.set([]);
    this.lockError.set('');
  }

  price(tierName: string, ev: any): number {
    const found = (ev?.tiers || []).find((t: any) => t.name === tierName);
    if (found) return Number(found.price);
    return Math.round((ev?.base_price || 0) * (MULT[tierName] ?? 1));
  }

  pick(label: string) {
    const seat = this.seats().find(x => x.label === label);
    if (!seat || seat.booked || seat.locked) return;
    const cur = this.sel();
    if (cur.includes(label)) {
      this.sel.set(cur.filter(s => s !== label));
    } else {
      if (cur.length >= 10) { alert('You can select a maximum of 10 seats.'); return; }
      this.sel.set([...cur, label]);
    }
    this.appliedCoupon.set(null);
  }

  totalPay(ev: any): number {
    if (this.mode() === 'quick') return this.price(this.category, ev) * this.qty;
    return this.sel().reduce((acc, lbl) => {
      const st = this.seats().find(s => s.label === lbl);
      return acc + (st ? Number(st.price) : this.price('General', ev));
    }, 0);
  }

  finalTotal(ev: any): number {
    const sub = this.totalPay(ev);
    const disc = this.appliedCoupon()?.discount_amount || 0;
    return Math.max(1, sub - disc);
  }

  summaryText(ev: any): string {
    if (this.mode() === 'quick') {
      return `${this.qty} × ${this.category} · Total ₹${this.totalPay(ev).toLocaleString('en-IN')}`;
    }
    return this.sel().length
      ? `${this.sel().join(', ')} · Total ₹${this.totalPay(ev).toLocaleString('en-IN')}`
      : 'Select seats';
  }

  canProceed(): boolean { return this.mode() === 'quick' ? this.qty >= 1 : this.sel().length > 0; }

  applyCoupon(ev: any) {
    this.couponError.set('');
    if (!this.auth.user()) { this.router.navigate(['/login']); return; }
    const code = this.couponInput.trim().toUpperCase();
    if (!code) { this.couponError.set('Enter a coupon code'); return; }
    const subtotal = this.totalPay(ev);
    if (subtotal <= 0) { this.couponError.set('Select seats or tickets first'); return; }
    this.api.post('/coupons/validate', { code, event_id: ev.id, subtotal }).subscribe({
      next: (r: any) => this.appliedCoupon.set(r),
      error: (er: any) => { this.appliedCoupon.set(null); this.couponError.set(er.error?.error || 'Invalid coupon'); }
    });
  }

  clearCoupon() { this.appliedCoupon.set(null); this.couponInput = ''; this.couponError.set(''); }

  checkout(ev: any) {
    if (!this.canProceed()) return;
    if (!this.auth.user()) { this.router.navigate(['/login']); return; }
    this.lockError.set('');
    this.payError.set('');
    this.busy.set(true);

    const body: any = {
      event_id: ev.id,
      coupon_code: this.appliedCoupon()?.code || undefined,
      idempotency_key: `ord-${ev.id}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    };
    if (this.mode() === 'seat') {
      body.seats = this.sel();
    } else {
      body.category = this.category;
      body.quantity = this.qty;
    }

    this.api.post('/payments/order', body).subscribe({
      next: (ord: any) => {
        this.busy.set(false);
        this.loadSeats(ev.id);
        if (ord.gateway === 'razorpay' && ord.key_id && window.Razorpay) {
          this.openRazorpayModal(ord, ev);
        } else {
          this.pendingOrder.set(ord);
        }
      },
      error: (er: any) => {
        this.busy.set(false);
        this.lockError.set(er.error?.error || 'Could not initiate checkout.');
        this.loadSeats(ev.id);
      }
    });
  }

  openRazorpayModal(ord: any, ev: any) {
    const u = this.auth.user();
    const rzp = new window.Razorpay({
      key: ord.key_id,
      amount: ord.amount,
      currency: ord.currency,
      name: 'Eventra',
      description: ev.title,
      order_id: ord.order_id,
      prefill: { name: u?.name || '', email: u?.email || '' },
      handler: (resp: any) => this.verifyOnBackend(resp),
      modal: {
        ondismiss: () => this.api.post('/payments/fail', { order_id: ord.order_id, cancelled: true }).subscribe(() => this.loadSeats(ev.id)),
      }
    });
    rzp.open();
  }

  completeSandboxPayment(ord: any) {
    this.busy.set(true);
    this.payError.set('');
    this.api.post('/payments/test-sim-sign', { order_id: ord.order_id }).subscribe({
      next: (signed: any) => this.verifyOnBackend(signed),
      error: (er: any) => {
        this.busy.set(false);
        this.payError.set(er.error?.error || 'Payment test signing failed.');
      }
    });
  }

  verifyOnBackend(payload: any) {
    this.api.post('/payments/verify', payload).subscribe({
      next: (res: any) => {
        this.busy.set(false);
        this.pendingOrder.set(null);
        this.sel.set([]);
        this.router.navigate(['/tickets', res.ticket_code]);
      },
      error: (er: any) => {
        this.busy.set(false);
        this.payError.set(er.error?.error || 'Payment verification failed.');
        if (this.eventId) this.loadSeats(this.eventId);
      }
    });
  }

  simulatePaymentFailure(ord: any) {
    this.api.post('/payments/fail', { order_id: ord.order_id, reason: 'Simulated payment failure' }).subscribe({
      next: () => {
        this.payError.set('Payment failed — locked seats have been released.');
        this.loadSeats(this.eventId);
        setTimeout(() => this.pendingOrder.set(null), 1200);
      },
      error: () => {}
    });
  }

  cancelPaymentModal(ord: any) {
    this.api.post('/payments/fail', { order_id: ord.order_id, cancelled: true }).subscribe({
      next: () => { this.pendingOrder.set(null); this.loadSeats(this.eventId); },
      error: () => this.pendingOrder.set(null)
    });
  }

  joinWaitlist(ev: any) {
    if (!this.auth.user()) { this.router.navigate(['/login']); return; }
    this.waitMsg.set('');
    this.waitErr.set('');
    this.api.post(`/events/${ev.id}/waitlist`, { tier_name: this.waitTier, quantity: this.qty }).subscribe({
      next: (r: any) => this.waitMsg.set(`Added to waiting list at position #${r.position}.`),
      error: (er: any) => this.waitErr.set(er.error?.error || 'Could not join waiting list')
    });
  }

  toggleFav() {
    const ev = this.e();
    if (!ev) return;
    if (!this.auth.user()) { this.router.navigate(['/login']); return; }
    this.api.post('/favorites', { kind: 'event', ref_id: ev.id }).subscribe((r: any) => {
      this.e.set({ ...ev, saved: r.saved });
    });
  }

  addReview() {
    const ev = this.e();
    if (!ev || !this.auth.user()) { this.router.navigate(['/login']); return; }
    this.api.post(`/events/${ev.id}/reviews`, this.rv).subscribe({
      next: () => this.load(ev.id),
      error: (er: any) => alert(er.error?.error || 'Failed to submit review')
    });
  }

  posterBg(ev: any): string {
    const c = VENUE_COLORS[ev.venue?.name] || '#6d3df5';
    return `linear-gradient(135deg, ${c}, #ec4899)`;
  }

  imgUrl(u: string): string { return img(u); }
  artistEmoji(name: string): string { return ARTIST_EMOJIS[name] || '🎸'; }

  mapEmbedUrl(ev: any): SafeResourceUrl | null {
    const v = ev?.venue;
    if (!v?.latitude || !v?.longitude) return null;
    const bbox = `${v.longitude - 0.015}%2C${v.latitude - 0.015}%2C${v.longitude + 0.015}%2C${v.latitude + 0.015}`;
    const url = `https://www.openstreetmap.org/export/embed.html?bbox=${bbox}&layer=mapnik&marker=${v.latitude}%2C${v.longitude}`;
    return this.sanitizer.bypassSecurityTrustResourceUrl(url);
  }

  mapDirectionsUrl(ev: any): string {
    if (!ev?.venue) return '#';
    const v = ev.venue;
    return `https://www.google.com/maps/search/${encodeURIComponent(v.name + ' ' + (v.address || v.city))}`;
  }
}
