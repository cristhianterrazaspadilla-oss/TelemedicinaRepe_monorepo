import { DatePipe, NgTemplateOutlet } from '@angular/common';
import { Component, effect, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { Booking, Preferences } from './assistant-api';

@Component({
  selector: 'app-booking-options',
  imports: [FormsModule, NgTemplateOutlet, DatePipe],
  templateUrl: './booking-options.html',
})
export class BookingOptions {
  readonly booking = input.required<Booking>();
  readonly busy = input(false);
  readonly search = output<Preferences>();
  readonly selectSlot = output<string>();
  readonly confirm = output<string>();
  readonly navigate = output<string>();
  protected readonly form = signal<Preferences>({ especialidad: null, fecha: null, franja: null, modalidad: null });
  protected readonly editing = signal(false);

  constructor() {
    effect(() => {
      this.form.set({ ...this.booking().preferencias });
      this.editing.set(false);
    });
  }

  protected submitSearch(): void {
    if (!this.busy()) this.search.emit(this.form());
  }

  protected edit<K extends keyof Preferences>(key: K, value: Preferences[K]): void {
    this.form.update((prefs) => ({ ...prefs, [key]: value }));
    this.editing.set(true);
  }
}
