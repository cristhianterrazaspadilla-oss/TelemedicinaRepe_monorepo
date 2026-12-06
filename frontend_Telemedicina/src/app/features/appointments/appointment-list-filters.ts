import { ParamMap } from '@angular/router';

const day = /^\d{4}-\d{2}-\d{2}$/;
const states = ['PENDIENTE', 'CONFIRMADA', 'COMPLETADA', 'CANCELADA'];

export function appointmentListFilters(params: ParamMap) {
  const date = params.get('fecha') ?? '';
  const from = params.get('desde') ?? '';
  const status = params.get('estado') ?? '';
  return {
    date: day.test(date) ? date : '',
    from: day.test(from) ? from : '',
    status: states.includes(status) ? status : '',
  };
}
