import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { useToast } from '../components/ui/toast';
import { api } from './api';
import { keys } from './queries';

/** "Start it": starts the local AI engine and refreshes the status light. */
export function useStartEngine() {
  const qc = useQueryClient();
  const toast = useToast();
  const { t } = useTranslation();
  return useMutation({
    mutationFn: api.startOllama,
    onSuccess: (r) => {
      if (r.running) toast(t('engine.started'), 'ok');
      else toast(t('engine.startFailed'), 'danger');
      void qc.invalidateQueries({ queryKey: keys.system });
    },
    onError: () => toast(t('engine.startFailed'), 'danger'),
  });
}
