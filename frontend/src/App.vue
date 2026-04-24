<template>
  <div class="app">
    <nav class="navbar">
      <h1 class="title">数据可检验子系统</h1>
      <div class="nav-links">
        <router-link to="/sessions" class="nav-link">视频审核</router-link>
        <router-link to="/devices" class="nav-link">设备健康</router-link>
        <router-link to="/audit-tasks" class="nav-link">审核结果</router-link>
      </div>
    </nav>
    <main class="content">
      <router-view />
    </main>
  </div>
</template>

<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Microsoft YaHei', sans-serif; background: #f0f2f5; color: #333; }
.app { min-height: 100vh; }
.navbar {
  background: linear-gradient(135deg, #1f4e79, #2c7da0);
  color: white;
  padding: 0 24px;
  display: flex;
  align-items: center;
  height: 56px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.15);
}
.title { font-size: 18px; font-weight: 600; margin-right: 40px; }
.nav-links { display: flex; gap: 4px; }
.nav-link {
  color: rgba(255,255,255,0.8);
  text-decoration: none;
  padding: 8px 16px;
  border-radius: 6px;
  font-size: 14px;
  transition: all 0.2s;
}
.nav-link:hover { background: rgba(255,255,255,0.15); color: white; }
.nav-link.router-link-active { background: rgba(255,255,255,0.2); color: white; font-weight: 600; }
.content { padding: 20px 24px; max-width: 1600px; margin: 0 auto; }
</style>
