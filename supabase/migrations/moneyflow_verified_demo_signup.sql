CREATE OR REPLACE FUNCTION liquidityos.provision_demo_member(p_user_id uuid, p_role text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE assigned text;
BEGIN
  IF p_role NOT IN ('treasury_analyst','treasury_approver','auditor') THEN
    RETURN NULL;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM auth.users u WHERE u.id = p_user_id AND u.email_confirmed_at IS NOT NULL AND u.raw_user_meta_data->>'moneyflow_demo_role' = p_role) THEN
    RETURN NULL;
  END IF;
  INSERT INTO liquidityos.app_memberships(user_id,role) VALUES(p_user_id,p_role) ON CONFLICT(user_id) DO NOTHING;
  SELECT m.role INTO assigned FROM liquidityos.app_memberships m WHERE m.user_id = p_user_id;
  RETURN assigned;
END;
$$;
REVOKE ALL ON FUNCTION liquidityos.provision_demo_member(uuid,text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION liquidityos.provision_demo_member(uuid,text) TO liquidityos_app;
