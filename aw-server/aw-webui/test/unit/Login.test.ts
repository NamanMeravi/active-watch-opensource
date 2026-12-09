import LoginComponent from '~/views/Login.vue';
import { setupEmployeeAccount, signInEmployee } from '~/util/employeeAuth';

jest.mock('~/util/employeeAuth', () => ({
  getEmployeeAuthStatus: jest.fn(),
  setupEmployeeAccount: jest.fn(),
  signInEmployee: jest.fn(),
}));

const Login: any = LoginComponent;

describe('admin login', () => {
  test('creates the first admin and redirects to live status', async () => {
    const replace = jest.fn().mockResolvedValue(undefined);
    (setupEmployeeAccount as jest.Mock).mockResolvedValue(undefined);
    const vm = {
      ...Login.data(),
      configured: false,
      name: 'Head Admin',
      username: 'admin',
      password: 'a-strong-password',
      passwordConfirm: 'a-strong-password',
      $route: { query: {} },
      $router: { replace },
    };

    await Login.methods.submit.call(vm);

    expect(setupEmployeeAccount).toHaveBeenCalledWith('Head Admin', 'admin', 'a-strong-password');
    expect(replace).toHaveBeenCalledWith('/workforce/live');
  });

  test('signs in with username and password and follows the redirect', async () => {
    const replace = jest.fn().mockResolvedValue(undefined);
    (signInEmployee as jest.Mock).mockResolvedValue(undefined);
    const vm = {
      ...Login.data(),
      configured: true,
      username: 'sita',
      password: 'a-strong-password',
      $route: { query: { redirect: '/workforce/reports' } },
      $router: { replace },
    };

    await Login.methods.submit.call(vm);

    expect(signInEmployee).toHaveBeenCalledWith('sita', 'a-strong-password');
    expect(replace).toHaveBeenCalledWith('/workforce/reports');
  });
});
