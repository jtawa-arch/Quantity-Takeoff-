-- Modelos grátis que responderam no teste de 18/12/2026, pela própria função `ia`:
-- gemini-3.5-flash-lite (11 s), gemini-3-flash-preview (31 s) e gemini-3.6-flash (33 s).
-- gemini-3.8-flash, gemini-3.7-flash, gemini-3.5-flash e gemini-flash-latest estavam sobrecarregados
-- ou não responderam em 60 s. A disponibilidade muda: ajuste com `python scripts/admin.py config definir`.

update public.config
   set modelos = '{
         "legenda":           {"modelo": "gemini-3.6-flash",      "reserva": "gemini-3-flash-preview", "esforco": "medium"},
         "validador":         {"modelo": "gemini-3.5-flash-lite", "reserva": "gemini-3.6-flash",       "esforco": "medium"},
         "validador_revisao": {"modelo": "gemini-3.6-flash",      "reserva": "gemini-3.5-flash-lite",  "esforco": "medium"},
         "coerencia":         {"modelo": "gemini-3.6-flash",      "reserva": "gemini-3.5-flash-lite",  "esforco": "medium"}
       }',
       precos = precos || '{"gemini-3-flash-preview": {"entrada": 0, "cache_escrita": 0, "cache_leitura": 0, "saida": 0}}',
       atualizado_em = now()
 where id = 1;
