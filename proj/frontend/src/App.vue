<template>
  <div class="app">
    <header class="topbar">
      <div class="brand" @click="state.view='home'">冰枸动漫网</div>
      <nav>
        <button @click="state.view='home'">发现大厅</button>
        <button v-if="state.user" @click="state.view='blindbox'; state.blindboxResult = null">番剧盲盒</button>
        <button v-if="state.user" @click="state.view='watch'; loadWatchlist()">追番清单</button>
        <button v-if="state.user" @click="state.view='ratings'; loadCommentRecords()">评论记录</button>
        <button v-if="isAdmin" @click="state.view='admin'; loadAdmin()">管理控制台</button>
      </nav>
      <div class="topbar-right">
        <form class="topbar-search" @submit.prevent="submitTopSearch">
          <span class="search-mark">⌕</span>
          <input v-model.trim="state.filters.q" placeholder="搜索动漫番剧">
        </form>
        <button class="theme-btn" @click="toggleTheme" :title="themeLabel">
          <span class="theme-txt">{{ themeLabel }}</span>
        </button>
        <div v-if="state.user" class="account user-menu" ref="userMenuRef" @touchstart.stop>
          <button class="notif-bell" @click="state.notifOpen = !state.notifOpen" @touchend.prevent="state.notifOpen = !state.notifOpen">
            <span class="bell-icon">🔔</span>
            <span v-if="state.unreadCount > 0" class="notif-badge">{{ state.unreadCount > 99 ? '99+' : state.unreadCount }}</span>
          </button>
          <div v-if="state.notifOpen" class="notif-dropdown" ref="notifRef">
            <div class="notif-head">
              <b>消息提醒</b>
              <button v-if="state.unreadCount > 0" @click="readAllNotifications">全部已读</button>
            </div>
            <div v-if="state.notifications.length === 0" class="notif-empty">暂无消息</div>
            <div v-else class="notif-list">
              <div v-for="n in state.notifications" :key="n.id" :class="['notif-item', { unread: !n.is_read }]" @click="openNotif(n)">
                <div class="notif-type">
                  <span v-if="n.type === 'like_comment'">❤️ 赞了你的评论</span>
                  <span v-else-if="n.type === 'like_reply'">❤️ 赞了你的回复</span>
                  <span v-else-if="n.type === 'reply_to_comment'">💬 回复了你的评论</span>
                  <span v-else>通知</span>
                </div>
                <p class="notif-preview">{{ n.actor_nickname }}：{{ n.content_preview }}</p>
                <small class="notif-time">{{ formatDate(n.created_at) }}</small>
              </div>
            </div>
          </div>
          <button class="user-trigger" @click="state.userMenuOpen = !state.userMenuOpen" @touchend.prevent="state.userMenuOpen = !state.userMenuOpen">
            <span class="avatar"><img v-if="state.user.avatar_url && !state.brokenImages[state.user.avatar_url]" :src="state.user.avatar_url" alt="" @error="state.brokenImages[state.user.avatar_url] = true"><span v-else>{{ (state.user.nickname || state.user.username || 'U').slice(0, 1).toUpperCase() }}</span></span>
            <span>{{ state.user.nickname }}</span>
          </button>
          <div class="user-dropdown" :class="{ open: state.userMenuOpen }">
            <button @click="openUserCenter()" @touchend.prevent="openUserCenter(); state.userMenuOpen=false">用户中心</button>
            <button @click="state.view='watch'; loadWatchlist(); state.userMenuOpen=false" @touchend.prevent="state.view='watch'; loadWatchlist(); state.userMenuOpen=false">我的追番</button>
            <button @click="state.view='ratings'; loadCommentRecords(); state.userMenuOpen=false" @touchend.prevent="state.view='ratings'; loadCommentRecords(); state.userMenuOpen=false">我的评论</button>
            <button @click="logout" @touchend.prevent="logout()">退出</button>
          </div>
        </div>
        <button v-else class="primary" @click="openAuth('login')"><span class="msi">login</span>登录 / 注册</button>
      </div>
    </header>

    <div v-if="state.error" class="toast error">{{ state.error }}</div>
    <div v-if="state.notice" class="toast">{{ state.notice }}</div>

    <div v-if="state.modal === 'auth'" class="modal-mask" @click.self="closeModal">
      <section class="panel modal-card auth-card" v-if="state.authMode === 'login'" @keydown.enter.prevent="login">
        <button class="modal-close" @click="closeModal">×</button>
        <h2>账号登录</h2>
        <input v-model="state.login.username" placeholder="用户名">
        <input v-model="state.login.password" type="password" placeholder="密码">
        <div class="captcha-box">
          <img :src="state.loginCaptcha.image" alt="登录验证码" @click="refreshCaptcha('login')">
          <button @click="refreshCaptcha('login')">换一张</button>
        </div>
        <input v-model="state.loginCaptcha.answer" maxlength="5" placeholder="请输入图片验证码">
        <button class="primary" @click="login">登录</button>
        <p class="auth-switch">还没有账号？<button @click="openAuth('register')">去注册</button></p>
        <p class="auth-switch auth-extra"><button @click="state.authMode='forgotPw'; state.loginForgotPw.username1=''; state.loginForgotPw.username2=''; state.loginForgotPw.new_password=''">忘记密码？</button>&nbsp;·&nbsp;<button @click="openAdminLogin()">管理员入口</button></p>
      </section>
      <section class="panel modal-card auth-card" v-else-if="state.authMode === 'register'">
        <button class="modal-close" @click="closeModal">×</button>
        <h2>新用户注册与兴趣探测器</h2>
        <input v-model="state.register.username" placeholder="用户名">
        <input v-model="state.register.nickname" placeholder="昵称">
        <input v-model="state.register.password" type="password" placeholder="密码">
        <div class="chips">
          <label v-for="t in state.tags" :key="t"><input v-model="state.register.interests" type="checkbox" :value="t">{{ t }}</label>
        </div>
        <div class="captcha-box">
          <img :src="state.registerCaptcha.image" alt="注册验证码" @click="refreshCaptcha('register')">
          <button @click="refreshCaptcha('register')">换一张</button>
        </div>
        <input v-model="state.registerCaptcha.answer" maxlength="5" placeholder="请输入图片验证码">
        <button class="primary" @click="register">注册</button>
        <p class="auth-switch">已有账号？<button @click="openAuth('login')">去登录</button></p>
      </section>
      <section class="panel modal-card auth-card" v-else-if="state.authMode === 'forgotPw'">
        <button class="modal-close" @click="closeModal">×</button>
        <h2>忘记密码</h2>
        <p class="muted" style="margin-bottom:12px">请输入两次您的账号以验证身份</p>
        <input v-model="state.loginForgotPw.username1" placeholder="输入账号">
        <input v-model="state.loginForgotPw.username2" placeholder="再次输入账号">
        <input v-model="state.loginForgotPw.new_password" type="password" placeholder="新密码，至少 6 位">
        <button class="primary" @click="loginForgotPassword">确认重置密码</button>
        <p class="auth-switch"><button @click="openAuth('login')">← 返回登录</button></p>
      </section>
    </div>

    <div v-if="state.modal === 'adminLogin'" class="modal-mask" @click.self="closeModal">
      <section class="panel modal-card auth-card admin-card" @keydown.enter.prevent="adminLoginFn">
        <button class="modal-close" @click="closeModal">×</button>
        <div class="admin-login-badge"><span class="msi">shield</span>管理员专属入口</div>
        <h2>管理员登录</h2>
        <input v-model="state.adminLogin.username" placeholder="管理员账号">
        <input v-model="state.adminLogin.password" type="password" placeholder="密码">
        <div class="captcha-box">
          <img :src="state.adminLoginCaptcha.image" alt="验证码" @click="refreshCaptcha('adminLogin')">
          <button @click="refreshCaptcha('adminLogin')">换一张</button>
        </div>
        <input v-model="state.adminLoginCaptcha.answer" maxlength="5" placeholder="请输入图片验证码">
        <button class="primary admin-primary-btn" @click="adminLoginFn">管理员登录</button>
        <p class="auth-switch"><button @click="openAuth('login')">← 返回普通登录</button></p>
      </section>
    </div>

    <div v-if="state.modal === 'accountView'" class="modal-mask" @click.self="closeModal">
      <section class="panel modal-card auth-card admin-card" @keydown.enter.prevent="submitAccountView">
        <button class="modal-close" @click="closeModal">×</button>
        <div class="admin-login-badge"><span class="msi">shield</span>敏感信息查看</div>
        <h2>查看账户信息</h2>
        <template v-if="!state.accountView.result">
          <p class="auth-switch">目标账号：<b>{{ state.accountView.target?.username }}</b></p>
          <p class="auth-switch">请输入你当前登录管理员账号的密码进行二次验证</p>
          <input v-model="state.accountView.admin_password" type="password" placeholder="当前管理员密码">
          <button class="primary admin-primary-btn" @click="submitAccountView">验证并查看</button>
        </template>
        <div v-else>
          <div class="log">账号：{{ state.accountView.result.username }}</div>
          <div class="log">昵称：{{ state.accountView.result.nickname }}</div>
          <div class="log">注册时间：{{ state.accountView.result.created_at || '未知' }}</div>
          <div class="log">注册 IP：{{ state.accountView.result.register_ip }}（{{ state.accountView.result.register_location }}）</div>
          <div class="log">最后登录：{{ state.accountView.result.last_login_at || '暂无记录' }}</div>
          <div class="log">登录 IP：{{ state.accountView.result.last_login_ip }}（{{ state.accountView.result.last_login_location }}）</div>
          <div class="log">客户端本地 IP：{{ state.accountView.result.client_local_ip ? state.accountView.result.client_local_ip + '（' + state.accountView.result.client_local_location + '）' : '浏览器已隐藏，无法读取' }}</div>
          <div class="log">公网出口 IP（HTTP/代理链路）：{{ state.accountView.result.client_public_ip || '暂无' }}{{ state.accountView.result.client_public_ip ? '（' + state.accountView.result.client_public_location + '）' : '' }}</div>
          <div class="log">WebRTC 直连 IP：{{ state.accountView.result.client_stun_ip || '暂无' }}{{ state.accountView.result.client_stun_ip ? '（' + state.accountView.result.client_stun_location + '）' : '' }}</div>
          <div class="log">代理检测：{{ state.accountView.result.proxy_detected ? '检测到代理 / VPN（HTTP 出口与直连 IP 不一致）' : '未检测到代理' }}</div>
          <div v-if="state.accountView.result.proxy_detected" class="log">代理地址：{{ state.accountView.result.client_public_ip }}（{{ state.accountView.result.client_public_location }}）</div>
          <div class="log">密码：{{ state.accountView.result.password_available ? state.accountView.result.password : '不可查看（历史账号仅存单向哈希，重置密码后可查看）' }}</div>
          <p class="auth-switch"><button @click="closeModal">关闭</button></p>
        </div>
      </section>
    </div>

    <Transition name="view-fade" mode="out-in">
    <main v-if="state.view === 'home'" key="home">
      <section class="home-columns" :class="{ 'guest-home': !state.user }">
        <section v-if="state.user" class="panel home-panel">
          <div class="section-head">
            <h2 data-en="For You">猜你喜欢<img class="mascot-img" src="/images/mascot.png?v=1" alt=""></h2>
            <button @click="refreshRecommendations" :disabled="state.recommendationRefreshing">{{ state.recommendationRefreshing ? '刷新中…' : '换一批' }}</button>
          </div>
          <div class="cards compact-cards">
            <article v-for="(a, i) in state.recommendations.slice(0,6)" :key="a.id" class="card" :style="{'--i':i}" @click="openDetail(a.id)">
              <img :src="coverSrc(a.cover_url)" :alt="a.title" @error="useFallbackCover" loading="lazy" referrerpolicy="no-referrer">
              <h3>{{ a.title }}</h3>
              <p>{{ a.tags.join(' / ') }}</p>
              <b>推荐分 {{ a.recommend_score }}</b>
            </article>
          </div>
        </section>

        <section class="panel home-panel discover-panel">
          <div class="section-head">
            <h2 data-en="Discover">综合发现大厅<img class="mascot-img" src="/images/mascot.png?v=1" alt=""></h2>
            <button class="filter-toggle-btn" @click="state.filtersOpen = !state.filtersOpen" :class="{ active: state.filtersOpen }" @touchend.prevent="state.filtersOpen = !state.filtersOpen">
              <span class="filter-toggle-label">{{ state.filtersOpen ? '收起' : '筛选' }}</span>
            </button>
          </div>
          <form class="filters inline-filters" v-show="state.filtersOpen" @submit.prevent="applyFilters">
            <select v-model="state.filters.tag" @change="applyFilters"><option value="">全部标签</option><option v-for="t in state.tags" :key="t">{{ t }}</option></select>
            <input v-model.trim="state.filters.year" placeholder="年份">
            <input v-model.trim="state.filters.min_score" placeholder="最低评分">
            <select v-model="state.filters.status_text" @change="applyFilters"><option value="">全部状态</option><option>连载</option><option>完结</option></select>
            <button class="primary" type="submit" :disabled="state.searching">{{ state.searching ? '搜索中…' : '筛选' }}</button>
          </form>
          <p v-if="state.searching" class="muted">正在搜索，请稍候...</p>
          <p v-else-if="!state.animes.length" class="muted">没有找到符合条件的番剧</p>
          <div class="cards compact-cards discover-cards">
            <article v-for="(a, i) in state.animes" :key="a.id" class="card" :style="{'--i':i}" @click="openDetail(a.id)">
              <img :src="coverSrc(a.cover_url)" :alt="a.title" @error="useFallbackCover" loading="lazy" referrerpolicy="no-referrer">
              <h3>{{ a.title }}</h3>
              <p>{{ a.year }} · {{ a.status }} · {{ a.score }}</p>
              <p>{{ a.tags.join(' / ') }}</p>
            </article>
          </div>
          <div class="pagination" v-if="state.animeTotalPages > 1">
            <button class="pg-btn" @click="gotoPage(state.animePage - 1)" :disabled="state.animePage === 1">‹</button>
            <template v-for="p in paginationPages" :key="p">
              <button v-if="p !== '...'" :class="['pg-btn', { active: p === state.animePage }]" @click="gotoPage(p)">{{ p }}</button>
              <span v-else class="pg-dots">…</span>
            </template>
            <button class="pg-btn" @click="gotoPage(state.animePage + 1)" :disabled="state.animePage === state.animeTotalPages">›</button>
          </div>
        </section>
      </section>
    </main>
    <main v-else-if="state.view === 'userCenter' && state.user" key="userCenter" class="user-center">
      <div class="panel profile-hero">
        <div v-if="state.user.avatar_url && !state.brokenImages[state.user.avatar_url]" class="profile-hero-bg" :style="{ backgroundImage: `url(${state.user.avatar_url})` }"></div>
        <div class="profile-avatar hero-avatar">
          <img v-if="state.user.avatar_url && !state.brokenImages[state.user.avatar_url]" :src="state.user.avatar_url" alt="" @error="state.brokenImages[state.user.avatar_url] = true">
          <span v-else>{{ (state.user.nickname || state.user.username || 'U').slice(0,1).toUpperCase() }}</span>
        </div>
        <h2 class="profile-hero-name">{{ state.user.nickname }}</h2>
        <p class="profile-hero-username">@{{ state.user.username }}</p>
        <div class="profile-hero-stats">
          <div class="stat"><b>{{ state.watchlist.length }}</b><span>追番</span></div>
          <div class="stat"><b>{{ state.commentRecords.length }}</b><span>评论</span></div>
          <div class="stat"><b>{{ state.user.interests?.length || 0 }}</b><span>兴趣标签</span></div>
        </div>
      </div>

      <section v-if="state.userPanel === 'overview'" class="panel profile-main">
        <div class="profile-info-head">
          <h2>个人信息</h2>
          <div class="profile-edit-actions">
            <button class="ghost" @click="openUserPanel('profile')"><span class="msi">edit</span>修改头像与名字</button>
            <button class="ghost" @click="openUserPanel('password')"><span class="msi">lock</span>修改密码</button>
          </div>
        </div>
        <div class="profile-overview">
          <div><span>昵称</span><b>{{ state.user.nickname }}</b></div>
          <div><span>账号</span><b>{{ state.user.username }}</b></div>
          <div><span>兴趣数量</span><b>{{ validUserInterests.length }}</b></div>
        </div>
        <div class="profile-interests-head">
          <h3>当前爱好标签</h3>
          <button class="ghost" @click="openUserPanel('interests')"><span class="msi">label</span>修改爱好标签</button>
        </div>
        <div class="chips readonly-chips">
          <span v-for="t in validUserInterests" :key="t">{{ t }}</span>
          <span v-if="!validUserInterests.length">还没有选择兴趣标签</span>
        </div>
      </section>

      <section v-if="state.userPanel === 'profile'" class="panel profile-main">
        <div class="profile-info-head">
          <h2>修改头像与名字</h2>
          <button class="ghost" @click="state.userPanel='overview'"><span class="msi">arrow_back</span>返回</button>
        </div>
        <input type="file" accept="image/*" @change="uploadAvatar">
        <input v-model="state.profile.nickname" placeholder="昵称">
        <button class="primary" @click="saveProfile">保存资料</button>
      </section>

      <section v-if="state.userPanel === 'password'" class="panel profile-main">
        <div class="profile-info-head">
          <h2>修改密码</h2>
          <button class="ghost" @click="state.userPanel='overview'"><span class="msi">arrow_back</span>返回</button>
        </div>
        <input v-model="state.password.old_password" type="password" placeholder="原密码">
        <input v-model="state.password.new_password" type="password" placeholder="新密码，至少 6 位">
        <div class="pw-actions">
          <button class="primary" @click="changePassword">修改密码</button>
          <button class="ghost" @click="openUserPanel('forgotPassword')">忘记原密码？</button>
        </div>
      </section>

      <section v-if="state.userPanel === 'forgotPassword'" class="panel profile-main">
        <div class="profile-info-head">
          <h2>重置密码</h2>
          <button class="ghost" @click="state.userPanel='password'"><span class="msi">arrow_back</span>返回</button>
        </div>
        <p class="muted" style="margin-bottom:12px">请输入两次您的账号以验证身份</p>
        <input v-model="state.forgotPw.username1" placeholder="输入账号">
        <input v-model="state.forgotPw.username2" placeholder="再次输入账号">
        <input v-model="state.forgotPw.new_password" type="password" placeholder="新密码，至少 6 位">
        <button class="primary" @click="resetPassword">确认重置密码</button>
      </section>

      <section v-if="state.userPanel === 'interests'" class="panel profile-main">
        <div class="profile-info-head">
          <h2>修改爱好标签</h2>
          <button class="ghost" @click="state.userPanel='overview'"><span class="msi">arrow_back</span>返回</button>
        </div>
        <div class="chips">
          <label v-for="t in state.tags" :key="t"><input v-model="state.register.interests" type="checkbox" :value="t">{{ t }}</label>
        </div>
        <button class="primary" @click="saveInterests">保存兴趣</button>
      </section>
    </main>
    <main v-else-if="state.view === 'detail' && state.selected" key="detail" class="detail">
      <button @click="state.view='home'">返回</button>
      <section class="panel detail-head">
        <img :src="coverSrc(state.selected.cover_url)" :alt="state.selected.title" @error="useFallbackCover" referrerpolicy="no-referrer">
        <div>
          <h1>{{ state.selected.title }}</h1>
          <p v-if="state.selected.original_title" class="original-title">原名：{{ state.selected.original_title }}</p>
          <p>{{ state.selected.summary }}</p>
          <p v-if="state.selected.original_summary" class="original-title">原文简介：{{ state.selected.original_summary }}</p>
          <p>制作：{{ state.selected.studio }}<template v-if="state.selected.cast && !hasJapanese(state.selected.cast)"> ｜ 声优：{{ state.selected.cast }}</template></p>
          <p>原站评分 {{ state.selected.score }} ｜ 本站评分 {{ siteScoreText(state.selected) }} ｜ 点击 {{ state.selected.clicks }}</p>
          <div class="play-box">
            <a v-if="state.selected.play_url" class="primary play-link" :href="cleanPlayUrl(state.selected)" target="_blank" rel="noopener noreferrer">去 {{ state.selected.play_source || '播放源' }} 播放</a>
            <div v-else>
              <b>播放源搜索</b>
              <div class="play-sources">
                <a v-for="s in playSearchSources(state.selected.title)" :key="s.name" :href="s.url" target="_blank" rel="noopener noreferrer">{{ s.name }}</a>
              </div>
            </div>
          </div>
          <div v-if="state.user" class="detail-actions">
            <button class="primary" @click="openWatchEdit">更新追番</button>
            <button @click="openRatingEdit">提交评分</button>
          </div>
          <div v-else class="detail-actions">
            <button class="primary" @click="openAuth('login')">登录后追番和评分</button>
          </div>
        </div>
      </section>
      <div class="section-head review-switch-head">
        <h2 :data-en="state.reviewTab === 'short' ? 'Short Reviews' : 'Long Reviews'">{{ state.reviewTab === 'short' ? '短评' : '长评' }}<img class="mascot-img" src="/images/mascot.png?v=1" alt=""></h2>
        <div class="review-tabs">
          <button :class="{active: state.reviewTab === 'short'}" @click="state.reviewTab='short'">短评 {{ state.selected.short_comments?.length || 0 }}</button>
          <button :class="{active: state.reviewTab === 'long'}" @click="state.reviewTab='long'">长评 {{ state.selected.long_reviews?.length || 0 }}</button>
        </div>
      </div>
      <template v-if="state.reviewTab === 'short'">
        <div v-if="!state.selected.short_comments?.length" class="panel empty-state">还没有短评，第一条等你写。</div>
        <div v-else class="panel comment-bili-list">
          <div v-for="c in state.selected.short_comments" :key="c.id || c.created_at" class="comment-bili">
            <div class="comment-bili-avatar">
              <img v-if="c.avatar_url" :src="coverSrc(c.avatar_url)" :alt="c.user" @error="useFallbackCover">
              <span v-else>{{ (c.user || 'U').slice(0,1).toUpperCase() }}</span>
            </div>
            <div class="comment-bili-body">
              <div class="comment-bili-name">{{ c.user }}</div>
              <div class="comment-bili-text">{{ c.comment }}</div>
              <div class="comment-bili-footer">{{ formatDate(c.created_at) }}</div>
              <div class="comment-reply-action">
                <button :class="{active: c.liked_by_me}" @click="toggleLikeComment(c.id, c.liked_by_me)">
                  <span class="like-icon">{{ c.liked_by_me ? '❤️' : '🤍' }}</span> {{ c.likes || 0 }}
                </button>
                <button @click="toggleReplyBox(c.id)">回复 {{ c.replies?.length || 0 }}</button>
              </div>
              <div v-if="state.openReplyBoxes[c.id]" class="reply-list">
                <div v-for="r in c.replies" :key="r.id || r.created_at" class="reply-item">
                  <img v-if="r.avatar_url" :src="coverSrc(r.avatar_url)" :alt="r.user" @error="useFallbackCover">
                  <span v-else class="reply-avatar">{{ (r.user || 'U').slice(0,1).toUpperCase() }}</span>
                  <div class="reply-body">
                    <div class="reply-main"><b>{{ r.user }}</b><p>{{ r.content }}</p><small>{{ formatDate(r.created_at) }}</small></div>
                    <div class="reply-actions">
                      <button :class="{active: r.liked_by_me}" @click="toggleLikeReply(r.id, r.liked_by_me)">
                        <span class="like-icon">{{ r.liked_by_me ? '❤️' : '🤍' }}</span> {{ r.likes || 0 }}
                      </button>
                      <button v-if="canDeleteReply(r)" class="reply-delete" @click="deleteReply(r.id)">删除</button>
                    </div>
                  </div>
                </div>
              </div>
              <div v-if="state.user && state.openReplyBoxes[c.id]" class="reply-box">
                <div class="emoji-bar"><button v-for="e in emojis" :key="e" @click="addReplyEmoji(c.id, e)">{{ e }}</button></div>
                <div class="reply-input-row">
                  <input v-model="state.replyDrafts[c.id]" maxlength="500" placeholder="回复这条短评，也可以发个表情">
                  <button @click="submitReply(c.id)">回复</button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </template>
      <template v-else>
        <div v-if="!state.selected.long_reviews?.length" class="panel empty-state">还没有长评，写下更完整的观后感吧。</div>
        <div v-else class="long-review-grid">
          <article v-for="c in state.selected.long_reviews" :key="c.id || c.created_at" class="panel long-review-card">
            <div class="long-review-head">
              <b>{{ c.user }}</b>
              <span>{{ formatDate(c.created_at) }}</span>
            </div>
            <p>{{ c.comment }}</p>
            <div class="comment-reply-action">
              <button :class="{active: c.liked_by_me}" @click="toggleLikeComment(c.id, c.liked_by_me)">
                <span class="like-icon">{{ c.liked_by_me ? '❤️' : '🤍' }}</span> {{ c.likes || 0 }}
              </button>
              <button @click="toggleReplyBox(c.id)">回复 {{ c.replies?.length || 0 }}</button>
            </div>
            <div v-if="state.openReplyBoxes[c.id]" class="reply-list">
              <div v-for="r in c.replies" :key="r.id || r.created_at" class="reply-item">
                <img v-if="r.avatar_url" :src="coverSrc(r.avatar_url)" :alt="r.user" @error="useFallbackCover">
                <span v-else class="reply-avatar">{{ (r.user || 'U').slice(0,1).toUpperCase() }}</span>
                <div class="reply-body">
                  <div class="reply-main"><b>{{ r.user }}</b><p>{{ r.content }}</p><small>{{ formatDate(r.created_at) }}</small></div>
                  <div class="reply-actions">
                    <button :class="{active: r.liked_by_me}" @click="toggleLikeReply(r.id, r.liked_by_me)">
                      <span class="like-icon">{{ r.liked_by_me ? '❤️' : '🤍' }}</span> {{ r.likes || 0 }}
                    </button>
                    <button v-if="canDeleteReply(r)" class="reply-delete" @click="deleteReply(r.id)">删除</button>
                  </div>
                </div>
              </div>
            </div>
            <div v-if="state.user && state.openReplyBoxes[c.id]" class="reply-box">
              <div class="emoji-bar"><button v-for="e in emojis" :key="e" @click="addReplyEmoji(c.id, e)">{{ e }}</button></div>
              <div class="reply-input-row">
                <input v-model="state.replyDrafts[c.id]" maxlength="500" placeholder="回复这篇长评，也可以发个表情">
                <button @click="submitReply(c.id)">回复</button>
              </div>
            </div>
          </article>
        </div>
      </template>
      <div class="section-head">
        <h2 data-en="Similar">相似拓展<img class="mascot-img" src="/images/mascot.png?v=1" alt=""></h2>
        <button @click="refreshSimilar" :disabled="state.similarRefreshing">{{ state.similarRefreshing ? '刷新中…' : '换一批' }}</button>
      </div>
      <p v-if="state.similarLoading" class="muted">相似推荐正在加载…</p>
      <div class="cards">
        <article v-for="(a, i) in state.similar" :key="a.id" class="card" :style="{'--i':i}" @click="openDetail(a.id)"><img :src="coverSrc(a.cover_url)" :alt="a.title" @error="useFallbackCover" loading="lazy" referrerpolicy="no-referrer"><h3>{{ a.title }}</h3><p>相似度 {{ a.similarity }}</p></article>
      </div>
    </main>
    <main v-else-if="state.view === 'watch'" key="watch">
      <div class="page-head"><h1>追番清单<img class="mascot-img" src="/images/m3.png" alt=""></h1><p class="muted">所有进度自动同步，回归继续看番。</p></div>
      <div v-if="!state.watchlist.length" class="panel empty-state">还没有追番记录，去发现大厅挑一部喜欢的番剧吧。</div>
      <div v-else class="cards compact-cards discover-cards">
        <article v-for="(w, i) in state.watchlist" :key="w.id" class="card" :style="{'--i':i}" @click="openDetail(w.anime.id)">
          <img :src="coverSrc(w.anime.cover_url)" :alt="w.anime.title" @error="useFallbackCover" loading="lazy" referrerpolicy="no-referrer">
          <h3>{{ w.anime.title }}</h3>
          <p>{{ w.anime.year }} · {{ w.anime.status }}</p>
          <div class="watch-card-progress">
            <div class="wcp-bar"><div class="wcp-fill" :style="{ width: w.anime.episodes ? Math.min(100, w.progress / w.anime.episodes * 100) + '%' : '0%' }"></div></div>
            <span class="wcp-label">{{ w.state }} · {{ w.progress }}/{{ w.anime.episodes }} 集</span>
          </div>
          <div class="watch-card-actions">
            <button class="ghost strong" @click.stop="deleteWatch(w.anime.id)">删除追番</button>
          </div>
        </article>
      </div>
    </main>
    <main v-else-if="state.view === 'ratings'" key="ratings">
      <div class="page-head"><h1>我的评论记录<img class="mascot-img" src="/images/m3.png" alt=""></h1><p class="muted">温柔记录每一次心动与吐槽。</p></div>
      <div v-if="!state.commentRecords.length" class="panel empty-state">暂无评论记录，去动漫详情页提交第一条评论吧。</div>
      <div v-for="r in state.commentRecords" :key="r.id" class="panel comment-record">
        <div class="comment-record-head">
          <h3 class="clickable-text" @click="openDetail(r.anime.id)">{{ r.anime.title }}</h3>
          <span class="comment-time">{{ formatDate(r.created_at) }}</span>
        </div>
        <p>{{ r.comment }}</p>
        <div class="comment-actions"><button class="ghost" @click="deleteComment(r.id)">删除评论</button></div>
      </div>
    </main>
    <main v-else-if="state.view === 'blindbox' && state.user" key="blindbox">
      <div class="page-head"><h1>🎁 番剧盲盒<img class="mascot-img" src="/images/m3.png" alt=""></h1><p class="muted">根据你的兴趣标签，随机抽取一部番剧。</p></div>
      <div class="blindbox-page">
        <div v-if="!state.blindboxResult" class="panel blindbox-card">
          <div class="blindbox-body">
            <p class="blindbox-desc">点击下方按钮，从动漫库中随机抽取一部与你兴趣相关的番剧</p>
            <button class="primary blindbox-btn" @click="drawBlindbox" :disabled="state.blindboxLoading">
              {{ state.blindboxLoading ? '抽取中…' : '点击抽取' }}
            </button>
          </div>
        </div>
        <div v-else class="panel blindbox-result-detail">
          <div class="blindbox-detail-head">
            <img :src="coverSrc(state.blindboxResult.cover_url)" :alt="state.blindboxResult.title" @error="useFallbackCover" referrerpolicy="no-referrer">
            <div class="blindbox-detail-info">
              <h2>{{ state.blindboxResult.title }}</h2>
              <p v-if="state.blindboxResult.original_title" class="original-title">原名：{{ state.blindboxResult.original_title }}</p>
              <p>{{ state.blindboxResult.summary }}</p>
              <p>制作：{{ state.blindboxResult.studio }}<template v-if="state.blindboxResult.cast && !hasJapanese(state.blindboxResult.cast)"> ｜ 声优：{{ state.blindboxResult.cast }}</template></p>
              <p>原站评分 {{ state.blindboxResult.score }} ｜ 本站评分 {{ siteScoreText(state.blindboxResult) }} ｜ 点击 {{ state.blindboxResult.clicks }}</p>
              <div class="play-box">
                <a v-if="state.blindboxResult.play_url" class="primary play-link" :href="cleanPlayUrl(state.blindboxResult)" target="_blank" rel="noopener noreferrer">去 {{ state.blindboxResult.play_source || '播放源' }} 播放</a>
                <div v-else>
                  <b>播放源搜索</b>
                  <div class="play-sources">
                    <a v-for="s in searchSources(state.blindboxResult.title)" :key="s.name" :href="s.url" target="_blank" rel="noopener noreferrer">{{ s.name }}</a>
                  </div>
                </div>
              </div>
              <div class="blindbox-detail-actions">
                <button class="primary" @click="openDetail(state.blindboxResult.id)">查看详情</button>
                <button @click="drawBlindbox">再抽一次</button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </main>
    <main v-else-if="state.view === 'admin' && isAdmin" key="admin">
      <div class="page-head"><h1>管理控制台</h1><p class="muted">实时洞察平台运营数据，掌控全局。</p></div>
      <section v-if="state.dashboard" class="metrics">
        <div>用户数<b>{{ state.dashboard.total_users }}</b></div>
        <div>动漫数<b>{{ state.dashboard.total_animes }}</b></div>
        <div>评分数<b>{{ state.dashboard.total_ratings }}</b></div>
        <div>DAU<b>{{ state.dashboard.dau }}</b></div>
      </section>
      <section v-if="state.dashboard" class="dashboard-cards">
        <div class="panel dashboard-card">
          <h3>系统状态</h3>
          <p class="dash-big" :class="state.dashboard.system_status === '运行正常' ? 'status-ok' : 'status-warn'">{{ state.dashboard.system_status }}</p>
          <span class="dash-sub">{{ state.dashboard.system_health }}</span>
        </div>
        <div class="panel dashboard-card">
          <h3>崩溃检测</h3>
          <p class="dash-big" :class="state.dashboard.crash_detected ? 'status-warn' : 'status-ok'">{{ state.dashboard.crash_detected ? '检测到异常' : '无异常' }}</p>
          <span class="dash-sub">自动监控中</span>
        </div>
        <div class="panel dashboard-card">
          <h3>用户操作记录</h3>
          <div v-for="l in state.dashboard.recent_logs" :key="l.created_at" class="dash-log">{{ l.created_at.slice(11,16) }} {{ l.actor }} {{ l.action }}</div>
        </div>
        <div class="panel dashboard-card">
          <h3>行为分析（今日）</h3>
          <div class="dash-stat-row"><span>登录</span><b>{{ state.dashboard.behavior_stats?.today_logins || 0 }}</b></div>
          <div class="dash-stat-row"><span>评分</span><b>{{ state.dashboard.behavior_stats?.today_ratings || 0 }}</b></div>
          <div class="dash-stat-row"><span>评论</span><b>{{ state.dashboard.behavior_stats?.today_comments || 0 }}</b></div>
        </div>
      </section>
      <div class="admin-layout">
        <aside class="admin-sidebar">
          <button :class="{ active: state.adminTab === 'settings' }" @click="state.adminTab = 'settings'">推荐与任务参数</button>
          <button :class="{ active: state.adminTab === 'create' }" @click="state.adminTab = 'create'">新增动漫</button>
          <button :class="{ active: state.adminTab === 'bangumi' }" @click="state.adminTab = 'bangumi'">Bangumi 批量导入</button>
          <button :class="{ active: state.adminTab === 'content' }" @click="state.adminTab = 'content'">内容管理</button>
          <button :class="{ active: state.adminTab === 'logs' }" @click="state.adminTab = 'logs'">审计日志</button>
          <button :class="{ active: state.adminTab === 'users' }" @click="state.adminTab = 'users'">用户管理</button>
        </aside>
        <div class="admin-content">
          <div v-if="state.adminTab === 'settings' && state.settings" class="panel">
            <h2>推荐与任务参数</h2>
            <input v-model.number="state.settings.cf_weight" placeholder="协同过滤权重"><input v-model.number="state.settings.tag_weight" placeholder="标签权重"><input v-model.number="state.settings.page_size" placeholder="分页数量"><input v-model.number="state.settings.cache_ttl" placeholder="缓存TTL"><input v-model="state.settings.bangumi_api_key" placeholder="外部API Key"><input v-model="state.settings.cron_expression" placeholder="Cron"><label><input v-model="state.settings.task_enabled" type="checkbox">启用定时任务</label><button @click="saveSettings">保存</button>
          </div>
          <div v-if="state.adminTab === 'create'" class="panel">
            <h2>新增动漫</h2>
            <input v-model="state.form.title" placeholder="标题"><input v-model="state.form.tags" placeholder="标签逗号分隔"><input v-model.number="state.form.year" placeholder="年份"><input v-model.number="state.form.score" placeholder="评分"><input v-model.number="state.form.episodes" placeholder="集数"><input v-model="state.form.play_source" placeholder="播放源名称，例如 B站"><input v-model="state.form.play_url" placeholder="官方播放链接"><textarea v-model="state.form.summary" placeholder="简介"></textarea><button @click="createAnime">新增</button>
          </div>
          <div v-if="state.adminTab === 'bangumi'" class="panel">
            <h2>Bangumi 批量导入</h2>
            <input v-model="state.bangumi.keywords" placeholder="关键词，逗号分隔，例如 动画,新番,热门"><input v-model.number="state.bangumi.max_items" type="number" min="1" max="2000" placeholder="导入数量"><input v-model.number="state.bangumi.page_size" type="number" min="1" max="50" placeholder="每页数量"><input v-model.number="state.bangumi.sleep_seconds" type="number" min="0.2" max="10" step="0.1" placeholder="请求间隔秒数"><button class="primary" @click="importBangumi">开始导入</button><p v-if="state.bangumi.result">{{ state.bangumi.result }}</p>
          </div>
          <div v-if="state.adminTab === 'content'" class="panel">
            <h2>内容管理</h2>
            <table><tbody><tr><th>ID</th><th>标题</th><th>标签</th><th>操作</th></tr><tr v-for="a in state.adminAnimes" :key="a.id"><td>{{ a.id }}</td><td>{{ a.title }}</td><td>{{ a.tags.join(',') }}</td><td><button @click="deleteAnime(a.id)">删除</button></td></tr></tbody></table>
          </div>
          <div v-if="state.adminTab === 'logs'" class="panel">
            <h2>审计日志</h2>
            <div v-for="l in state.logs" :key="l.id" class="log">{{ l.created_at }} ｜ {{ l.actor }} ｜ {{ l.action }} ｜ {{ l.ip }} ｜ {{ l.status_code }}</div>
          </div>
          <div v-if="state.adminTab === 'users'" class="panel">
            <h2>用户管理</h2>
            <table><tbody><tr><th>ID</th><th>用户名</th><th>昵称</th><th>角色</th><th>状态</th><th>操作</th></tr><tr v-for="u in state.adminUsers" :key="u.id"><td>{{ u.id }}</td><td>{{ u.username }}</td><td>{{ u.nickname }}</td><td>{{ u.role }}</td><td><span :class="u.is_active ? 'status-active' : 'status-inactive'">{{ u.is_active ? '正常' : '已禁用' }}</span></td><td><button :class="u.is_active ? 'danger' : 'primary'" @click="toggleUserActive(u)">{{ u.is_active ? '禁止登录' : '允许登录' }}</button><button v-if="state.userResetForm.id !== u.id" @click="state.userResetForm = { id: u.id, password: '' }">重置密码</button><template v-else><input v-model="state.userResetForm.password" placeholder="新密码（至少6位）" type="password"><button class="primary" @click="resetUserPassword(u)">确认</button><button @click="state.userResetForm = { id: null, password: '' }">取消</button></template><button @click="openAccountView(u)">查看账户</button></td></tr></tbody></table>
          </div>
        </div>
      </div>
    </main>
    </Transition>

    <div v-if="state.modal === 'watchEdit' && state.selected" class="modal-mask" @click.self="closeModal">
      <section class="panel modal-card auth-card">
        <button class="modal-close" @click="closeModal">×</button>
        <h2>更新追番</h2>
        <h3>{{ state.selected.title }}</h3>
        <select v-model="state.watch.state"><option>想看</option><option>在看</option><option>看过</option></select>
        <input v-model.number="state.watch.progress" type="number" min="0" :max="state.selected.episodes" placeholder="观看进度">
        <p>总集数：{{ state.selected.episodes }}</p>
        <button class="primary" @click="updateWatch">保存追番进度</button>
      </section>
    </div>

    <div v-if="state.modal === 'ratingEdit' && state.selected" class="modal-mask" @click.self="closeModal">
      <section class="panel modal-card auth-card">
        <button class="modal-close" @click="closeModal">×</button>
        <h2>提交本站评分与评论</h2>
        <h3>{{ state.selected.title }}</h3>
        <label class="rating-input-label"><span>评分</span><input v-model.number="state.rating.score" type="number" min="1" max="10" placeholder="1-10"></label>
        <div class="review-tabs modal-review-tabs">
          <button :class="{active: state.ratingTab === 'short'}" @click="state.ratingTab='short'">写短评</button>
          <button :class="{active: state.ratingTab === 'long'}" @click="state.ratingTab='long'">写长评</button>
        </div>
        <div class="emoji-bar modal-emoji-bar"><button v-for="e in emojis" :key="e" @click="addRatingEmoji(state.ratingTab === 'short' ? 'comment' : 'long_comment', e)">{{ e }}</button></div>
        <textarea v-if="state.ratingTab === 'short'" v-model="state.rating.comment" maxlength="500" placeholder="短评：一句话评价，适合快速吐槽或推荐"></textarea>
        <textarea v-else v-model="state.rating.long_comment" maxlength="2000" placeholder="长评：写下更完整的观后感、剧情分析或推荐理由"></textarea>
        <button class="primary" @click="submitRating">提交评分/评论</button>
      </section>
    </div>

  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'

const API = import.meta.env.VITE_API_BASE || '/api'

async function request(path, options = {}) {
  const controller = new AbortController()
  const { timeout = 12000, ...fetchOptions } = options
  const timer = setTimeout(() => controller.abort(), timeout)
  try {
    const token = localStorage.getItem('token')
    const headers = options.body instanceof FormData ? { ...(options.headers || {}) } : { 'Content-Type': 'application/json', ...(options.headers || {}) }
    if (token) headers.Authorization = `Bearer ${token}`
    const res = await fetch(`${API}${path}`, { ...fetchOptions, headers, signal: controller.signal })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || `请求失败（${res.status}）`)
    return data
  } catch (e) {
    if (e.name === 'AbortError') throw new Error('请求超时，请稍后重试')
    throw e
  } finally {
    clearTimeout(timer)
  }
}

const userMenuRef = ref(null)

const state = reactive({
  view: 'home', modal: '', authMode: 'login', userMenuOpen: false, userPanel: 'overview', reviewTab: 'short', ratingTab: 'short', searching: false, recommendationRefreshing: false, similarRefreshing: false, similarLoading: false, filtersOpen: false, user: null, token: localStorage.getItem('token'), error: '', notice: '', brokenImages: {},
  theme: 'system',
  login: { username: '', password: '' }, register: { username: '', password: '', nickname: '', interests: [] },
  loginCaptcha: { code: '', image: '', answer: '' }, registerCaptcha: { code: '', image: '', answer: '' }, adminLoginCaptcha: { code: '', image: '', answer: '' },
  tags: ['热血', '治愈', '搞笑', '恋爱', '校园', '奇幻', '科幻', '战斗', '冒险', '悬疑', '日常', '运动', '音乐', '美食', '国产', '少儿'],
  filters: { q: '', tag: '', year: '', min_score: '', status_text: '' },
  animes: [], animePage: 1, animeTotalPages: 1, recommendations: [], selected: null, similar: [], watchlist: [], commentRecords: [], replyDrafts: {}, openReplyBoxes: {}, notifications: [], unreadCount: 0, notifOpen: false,
  rating: { score: 10, comment: '', long_comment: '' }, watch: { state: '想看', progress: 0 },
  profile: { nickname: '', avatar_url: '' }, password: { old_password: '', new_password: '' }, forgotPw: { username1: '', username2: '', new_password: '' }, adminLogin: { username: '', password: '' }, accountView: { target: null, admin_password: '', result: null }, loginForgotPw: { username1: '', username2: '', new_password: '' },
  dashboard: null, settings: null, logs: [], adminAnimes: [], adminContentExpanded: false, adminLogExpanded: false, adminUserExpanded: false, adminUsers: [], userResetForm: { id: null, password: '' }, adminSettingsExpanded: false, adminCreateExpanded: false, adminBangumiExpanded: false, adminTab: 'settings',
  bangumi: { keywords: '动画,新番,热门', max_items: 50, page_size: 20, sleep_seconds: 1, result: '' },
  blindboxResult: null, blindboxLoading: false,
  form: { title: '', summary: '', cover_url: '', tags: '奇幻,冒险', year: 2024, score: 8.5, status: '连载', episodes: 12, studio: 'Kunpeng Studio', cast: '', play_url: '', play_source: '' }
})

const isAdmin = computed(() => state.user?.role === 'admin')
const emojis = ['😀', '😍', '😂', '🥰', '👍', '🔥', '😭', '🤔', '👏', '❤️']
const validUserInterests = computed(() => (state.user?.interests || []).filter(t => state.tags.includes(t)))
const paginationPages = computed(() => { const t = state.animeTotalPages, c = state.animePage; if (t <= 7) return Array.from({length: t}, (_, i) => i + 1); if (c <= 4) return [1, 2, 3, 4, 5, '...', t]; if (c >= t - 3) return [1, '...', t-4, t-3, t-2, t-1, t]; return [1, '...', c-1, c, c+1, '...', t] })

function flash(msg) { state.notice = msg; setTimeout(() => { state.notice = '' }, 2200) }
function fail(e) { state.error = e.message; setTimeout(() => { state.error = '' }, 3000) }
function logout() { localStorage.removeItem('token'); state.token = ''; state.user = null; state.userMenuOpen = false; state.notifOpen = false; state.view = 'home'; state.modal = ''; state.login.username = ''; state.login.password = '' }
function captchaCode() { return Array.from({ length: 5 }, () => 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'[Math.floor(Math.random() * 32)]).join('') }
function captchaSvg(code) {
  const chars = code.split('').map((c, i) => `<text x="${18 + i * 24}" y="${35 + Math.random() * 8}" font-size="${24 + Math.random() * 6}" font-weight="800" fill="${['#3157d5', '#7b4dff', '#e5484d', '#19a974'][i % 4]}" transform="rotate(${Math.random() * 24 - 12} ${18 + i * 24} 35)">${c}</text>`).join('')
  const lines = Array.from({ length: 5 }, () => `<line x1="${Math.random() * 150}" y1="${Math.random() * 48}" x2="${Math.random() * 150}" y2="${Math.random() * 48}" stroke="rgba(49,87,213,.35)" stroke-width="1.5"/>`).join('')
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="150" height="48" viewBox="0 0 150 48"><rect width="150" height="48" rx="12" fill="#eef3ff"/><path d="M0 34 Q35 10 70 30 T150 24" fill="none" stroke="#d8def3" stroke-width="3"/>${lines}${chars}</svg>`)}`
}
function refreshCaptcha(type) { const key = `${type}Captcha`; const code = captchaCode(); state[key].code = code; state[key].image = captchaSvg(code); state[key].answer = '' }
function verifyCaptcha(type) { const item = state[`${type}Captcha`]; if (item.answer.trim().toUpperCase() === item.code) return true; refreshCaptcha(type); fail(new Error('验证码错误，请重新输入')); return false }
function localizeText(text = '') {
  text = String(text || '')
  const direct = {
    '乙女怪獣キャラメリゼ': '少女怪兽焦糖味',
    'ぼっち・ざ・ろっく！': '孤独摇滚！',
    '劇場版 とっとこハム太郎 はむはむぱらだいちゅ! ハム太郎とふしぎのオニの絵本塔': '哈姆太郎剧场版：哈姆哈姆乐园！哈姆太郎与神秘鬼绘本塔',
    'JOJO的奇妙冒険 スターダストクルセイダース エジプト編': 'JOJO的奇妙冒险：星尘斗士 埃及篇',
    '呪術廻戦 懐玉・玉折 / 渋谷事変': '咒术回战：怀玉・玉折 / 涩谷事变',
    '剣風伝奇ベルセルク': '剑风传奇',
    '浪客剣心 -明治剣客浪漫譚-': '浪客剑心：明治剑客浪漫谭',
    '炎炎ノ消防隊 弐ノ章': '炎炎消防队 二之章'
  }
  if (direct[text]) return direct[text]
  if (text.includes('恋か、破壊か') && text.includes('赤石黒絵')) return '是恋爱，还是毁灭——。女高中生赤石黑绘（克洛伊）被原因不明的病症困扰。笨拙又不擅长与人交往的她，因为一次相遇爱上了班里受欢迎的男生南新汰。当少女意识到自己的恋心时，沉睡的力量被释放……恋爱与理性的冲突，颠覆少女漫画常识的冲击展开即将袭来！'
  return text
    .replaceAll('女子高生', '女高中生')
    .replaceAll('原因不明の病', '原因不明的病症')
    .replaceAll('恋か、破壊か', '恋爱，还是毁灭')
    .replaceAll('少女漫画', '少女漫画')
    .replaceAll('日本を襲う', '席卷日本')
    .replaceAll('制作：Bangumi ｜ 声优：', '制作：Bangumi ｜ 原名：')
}
function localizeAnime(anime) {
  if (!anime) return anime
  const title = localizeText(anime.title)
  const summary = localizeText(anime.summary)
  const cast = localizeText(anime.cast)
  return { ...anime, original_title: hasJapanese(anime.title) || (anime.cast && hasJapanese(anime.cast)) ? (anime.cast && hasJapanese(anime.cast) ? anime.cast : anime.title) : '', original_summary: hasJapanese(anime.summary) ? anime.summary : '', title: maskSensitiveText(hasJapanese(title) ? '中文译名待补充' : title), summary: maskSensitiveText(hasJapanese(summary) ? '该番剧简介暂未完成中文翻译，原文见下方。' : summary), studio: maskSensitiveText(localizeText(anime.studio)), cast: maskSensitiveText(hasJapanese(cast) ? '' : cast), status: maskSensitiveText(localizeText(anime.status)), tags: (anime.tags || []).map(x => maskSensitiveText(localizeText(x))).filter(x => !hasJapanese(x)) }
}
function maskSensitiveText(text = '') { return ['情色', '色情', '成人', '露骨', '裸露', '性爱', '性描写', 'R18', 'r18', '涉政', '政治敏感', '反动', '暴政', '政变', '独裁', '恐怖主义', '血腥', '虐杀', '猎奇', '自杀', '毒品', '赌博'].reduce((value, word) => value.replace(new RegExp(word, 'gi'), '*'.repeat(word.length)), text || '') }
function isMobileBrowser() { return /Android|iPhone|iPad|iPod|Mobile|HarmonyOS/i.test(navigator.userAgent || '') || (navigator.maxTouchPoints > 1 && window.innerWidth <= 768) }
function bilibiliSearchUrl(title) { const q = encodeURIComponent(decodeHtmlText(title || '')); return isMobileBrowser() ? `https://m.bilibili.com/search?keyword=${q}` : `https://search.bilibili.com/all?keyword=${q}` }
function playSearchSources(title) { const q = encodeURIComponent(title || ''); return [{ name: '哔哩哔哩', url: bilibiliSearchUrl(title) }, { name: '腾讯视频', url: `https://v.qq.com/x/search/?q=${q}` }, { name: '爱奇艺', url: `https://so.iqiyi.com/so/q_${q}` }, { name: '优酷', url: `https://so.youku.com/search_video/q_${q}` }] }
function hasJapanese(text) { return /[\u3040-\u30ff]/.test(text || '') }
function decodeHtmlText(text = '') { const el = document.createElement('textarea'); el.innerHTML = text; return el.value }
function cleanPlayUrl(anime) { const playUrl = decodeHtmlText(anime.play_url || ''); if ((anime.play_source || '').includes('哔哩哔哩') || /bilibili\.com/i.test(playUrl)) return bilibiliSearchUrl(anime.title || ''); return playUrl }
function siteScoreText(anime) { return anime?.site_rating_count ? `${anime.site_score}（${anime.site_rating_count}人）` : '暂无评分' }
const fallbackCover = `data:image/svg+xml;charset=utf-8,${encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="320" height="440" viewBox="0 0 320 440"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#e8edff"/><stop offset="1" stop-color="#f8fbff"/></linearGradient></defs><rect width="320" height="440" rx="28" fill="url(#g)"/><circle cx="160" cy="166" r="54" fill="#d7e1ff"/><path d="M118 274h84M96 314h128" stroke="#9cadde" stroke-width="18" stroke-linecap="round"/><text x="160" y="386" text-anchor="middle" font-size="26" font-weight="800" fill="#3157d5">暂无封面</text></svg>')}`
function coverSrc(url = '') { const value = decodeHtmlText(String(url || '')).trim(); if (!value) return fallbackCover; return value }
function useFallbackCover(event) { event.target.onerror = null; event.target.src = fallbackCover }
function addRatingEmoji(field, emoji) { state.rating[field] = `${state.rating[field] || ''}${emoji}` }
function addReplyEmoji(commentId, emoji) { state.replyDrafts[commentId] = `${state.replyDrafts[commentId] || ''}${emoji}` }
function toggleReplyBox(commentId) { state.openReplyBoxes[commentId] = !state.openReplyBoxes[commentId] }
function canDeleteReply(reply) { return state.user && (reply.user === state.user.nickname || state.user.role === 'admin') }
let clientNetReported = false
function parseIceIp(candidate) {
  const parts = String(candidate).split(' ')
  const addr = parts[4]
  if (!addr || addr === '0.0.0.0' || !/^\d{1,3}(\.\d{1,3}){3}$/.test(addr)) return null
  const typIdx = parts.indexOf('typ')
  return { addr, type: typIdx >= 0 ? parts[typIdx + 1] : '' }
}
async function reportClientNet() {
  if (clientNetReported) return
  clientNetReported = true
  const localIps = []
  let stunIp = ''
  try {
    const pc = new RTCPeerConnection({ iceServers: [{ urls: 'stun:stun.l.google.com:19302' }] })
    const candidates = []
    pc.onicecandidate = e => { if (e.candidate) candidates.push(e.candidate.candidate) }
    pc.createDataChannel('x')
    await pc.setLocalDescription(await pc.createOffer())
    await new Promise(r => setTimeout(r, 3500))
    pc.close()
    candidates.forEach(c => {
      const info = parseIceIp(c)
      if (!info) return
      if (info.type === 'srflx') stunIp = stunIp || info.addr
      else if (info.type === 'host') localIps.push(info.addr)
    })
  } catch {}
  // HTTP 请求会走系统代理；WebRTC 的 STUN 通常是直连。两者不一致即判定使用了代理/VPN
  let publicIp = ''
  try { const r = await fetch('https://api.ipify.org?format=json'); publicIp = (await r.json()).ip || '' } catch {}
  if (!publicIp) publicIp = stunIp
  if (!publicIp && !stunIp && !localIps.length) return
  try { await request('/me/client-net', { method: 'POST', body: JSON.stringify({ public_ip: publicIp, stun_ip: stunIp, local_ips: [...new Set(localIps)].slice(0, 5) }), timeout: 8000 }) } catch {}
}
async function loadMe() { if (state.token) { try { state.user = await request('/me'); state.user.interests = validUserInterests.value; state.register.interests = state.user.interests || []; await loadNotifications(); reportClientNet() } catch { logout() } } }
async function loadNotifications() { if (!state.user) return; try { const res = await request('/notifications'); state.notifications = res.notifications || []; state.unreadCount = res.unread_count || 0 } catch (e) { /* ignore */ } }
async function readAllNotifications() { if (!state.user || state.unreadCount === 0) return; try { await request('/notifications/read-all', { method: 'POST' }); await loadNotifications(); flash('全部已读') } catch (e) { fail(e) } }
async function openNotif(n) { try { if (!n.is_read) { await request(`/notifications/${n.id}/read`, { method: 'POST' }); n.is_read = true; state.unreadCount = Math.max(0, state.unreadCount - 1) } if (n.anime_id) { state.notifOpen = false; await openDetail(n.anime_id) } } catch (e) { fail(e) } }
function formatDate(iso) { if (!iso) return ''; try { const s = String(iso).replace(' ', 'T'); const utc = new Date(/[Zz]|[+-]\d{2}:?\d{2}$/.test(s) ? s : s + 'Z'); const bj = new Date(utc.getTime() + 8 * 3600000); const pad = n => String(n).padStart(2, '0'); return `${bj.getUTCFullYear()}-${pad(bj.getUTCMonth()+1)}-${pad(bj.getUTCDate())} ${pad(bj.getUTCHours())}:${pad(bj.getUTCMinutes())}:${pad(bj.getUTCSeconds())}` } catch { return String(iso) } }
function openUserCenter() { if (!state.user) return; state.userMenuOpen = false; state.userPanel = 'overview'; state.profile.nickname = state.user.nickname || ''; state.profile.avatar_url = state.user.avatar_url || ''; state.password.old_password = ''; state.password.new_password = ''; state.view = 'userCenter'; if (!state.watchlist.length) loadWatchlist(); if (!state.commentRecords.length) loadCommentRecords() }
function openUserPanel(panel) { state.userPanel = panel; if (panel === 'profile') { state.profile.nickname = state.user.nickname || ''; state.profile.avatar_url = state.user.avatar_url || '' } }
function closeModal() { state.modal = '' }
function openAuth(mode = 'login') { state.authMode = mode; state.modal = 'auth'; refreshCaptcha(mode) }
async function login() { if (!verifyCaptcha('login')) return; try { const data = await request('/auth/login', { method: 'POST', body: JSON.stringify(state.login) }); if (data.user.role === 'admin') { refreshCaptcha('login'); fail(new Error('管理员请使用管理员入口登录')); return } localStorage.setItem('token', data.token); state.token = data.token; state.user = data.user; state.register.interests = data.user.interests || []; closeModal(); flash('登录成功'); await loadAll() } catch (e) { refreshCaptcha('login'); fail(e) } }
function openAdminLogin() { state.modal = 'adminLogin'; refreshCaptcha('adminLogin'); state.adminLogin.username = ''; state.adminLogin.password = '' }
function openAccountView(u) { state.accountView = { target: u, admin_password: '', result: null }; state.modal = 'accountView' }
async function submitAccountView() { const target = state.accountView.target; if (!target || state.accountView.result) return; if (!state.accountView.admin_password) { fail(new Error('请输入当前管理员密码')); return } try { state.accountView.result = await request(`/admin/users/${target.id}/account`, { method: 'POST', body: JSON.stringify({ admin_password: state.accountView.admin_password }) }); state.accountView.admin_password = '' } catch (e) { fail(e) } }
async function adminLoginFn() { if (!verifyCaptcha('adminLogin')) return; try { const data = await request('/auth/login', { method: 'POST', body: JSON.stringify(state.adminLogin) }); if (data.user.role !== 'admin') { refreshCaptcha('adminLogin'); fail(new Error('该账号不是管理员，请使用普通登录')); return } localStorage.setItem('token', data.token); state.token = data.token; state.user = data.user; state.register.interests = data.user.interests || []; closeModal(); flash('管理员登录成功'); state.view = 'admin'; await loadAll() } catch (e) { refreshCaptcha('adminLogin'); fail(e) } }
async function loginForgotPassword() { if (!state.loginForgotPw.username1) { fail(new Error('请输入账号')); return } if (state.loginForgotPw.username1 !== state.loginForgotPw.username2) { fail(new Error('两次账号输入不一致')); return } if ((state.loginForgotPw.new_password || '').length < 6) { fail(new Error('新密码至少6位')); return } try { await request('/auth/reset-password', { method: 'POST', body: JSON.stringify({ username: state.loginForgotPw.username1, new_password: state.loginForgotPw.new_password }) }); flash('密码已重置，请重新登录'); state.authMode = 'login'; state.loginForgotPw.username1 = ''; state.loginForgotPw.username2 = ''; state.loginForgotPw.new_password = '' } catch (e) { fail(e) } }
async function register() { if (!verifyCaptcha('register')) return; try { const data = await request('/auth/register', { method: 'POST', body: JSON.stringify(state.register) }); localStorage.setItem('token', data.token); state.token = data.token; state.user = data.user; closeModal(); flash('注册成功'); await loadAll() } catch (e) { refreshCaptcha('register'); fail(e) } }
async function saveProfile() { try { state.user = await request('/me/profile', { method: 'PUT', body: JSON.stringify(state.profile) }); flash('资料已保存') } catch (e) { fail(e) } }
async function uploadAvatar(event) { const file = event.target.files?.[0]; if (!file) return; try { const form = new FormData(); form.append('file', file); state.user = await request('/me/avatar', { method: 'POST', body: form }); state.profile.avatar_url = state.user.avatar_url || ''; flash('头像已上传') } catch (e) { fail(new Error(e.message.includes('404') ? '头像上传接口不存在，请重启后端服务后再试' : e.message)) } finally { event.target.value = '' } }
async function changePassword() { try { await request('/me/password', { method: 'PUT', body: JSON.stringify(state.password) }); flash('密码已修改，即将退出登录'); setTimeout(() => logout(), 1500) } catch (e) { fail(e) } }
async function resetPassword() { if (!state.forgotPw.username1) { fail(new Error('请输入账号')); return } if (state.forgotPw.username1 !== state.forgotPw.username2) { fail(new Error('两次账号输入不一致')); return } if ((state.forgotPw.new_password || '').length < 6) { fail(new Error('新密码至少6位')); return } try { await request('/auth/reset-password', { method: 'POST', body: JSON.stringify({ username: state.forgotPw.username1, new_password: state.forgotPw.new_password }) }); flash('密码已重置，即将退出登录'); setTimeout(() => logout(), 1500) } catch (e) { fail(e) } }
async function saveInterests() { try { const data = await request('/me/interests', { method: 'PUT', body: JSON.stringify({ interests: state.register.interests.filter(t => state.tags.includes(t)) }) }); state.user.interests = data.interests.filter(t => state.tags.includes(t)); state.register.interests = state.user.interests; flash('兴趣已保存'); await loadRecommendations() } catch (e) { fail(e) } }
function normalizedFilters() {
  const values = {}
  Object.entries(state.filters).forEach(([k, v]) => {
    let value = String(v ?? '').trim()
    if (k === 'q' && value) {
      value = value.replace(/\s+/g, ' ').trim() // collapse spaces
    }
    if (value) values[k] = value
  })
  return values
}
async function applyFilters() { await loadAnimes(1) }
async function submitTopSearch() { state.view = 'home'; await applyFilters() }
async function loadAnimes(page, refresh = false) { if (state.searching) return; if (typeof page === 'number') state.animePage = page; state.searching = true; try { const p = new URLSearchParams(); Object.entries(normalizedFilters()).forEach(([k, v]) => p.append(k, v)); p.append('limit', '9'); p.append('offset', String((state.animePage - 1) * 9)); if (refresh) p.append('refresh', 'true'); const res = await request(`/animes?${p.toString()}`, { timeout: 8000 }); state.animes = res.items.map(localizeAnime); state.animeTotalPages = Math.max(1, Math.ceil(res.total / 9)) } finally { state.searching = false } }
async function gotoPage(p) { if (p < 1 || p > state.animeTotalPages || p === state.animePage) return; await loadAnimes(p); document.querySelector('.discover-panel')?.scrollIntoView({behavior:'smooth', block:'start'}) }
async function openDetail(id) { try { const cached = [...state.animes, ...state.recommendations, ...(state.watchlist || []).map(w => w.anime), ...state.similar].find(a => a && a.id === id); state.similar = []; state.similarLoading = true; state.reviewTab = 'short'; if (cached) { state.selected = cached; state.view = 'detail' } const detail = await request(`/animes/${id}`); state.selected = localizeAnime(detail); if (!cached) state.view = 'detail'; request(`/animes/${id}/similar`).then(rows => { state.similar = rows.map(localizeAnime) }).catch(() => {}).finally(() => { state.similarLoading = false }) } catch (e) { state.similarLoading = false; fail(e) } }
async function refreshSimilar() { if (!state.selected || state.similarRefreshing) return; state.similarRefreshing = true; state.similarLoading = true; try { state.similar = (await request(`/animes/${state.selected.id}/similar?refresh=true`)).map(localizeAnime) } catch (e) { fail(e) } finally { state.similarRefreshing = false; state.similarLoading = false } }
function openWatchEdit() { if (!state.user) { openAuth('login'); return } state.modal = 'watchEdit' }
function openRatingEdit() { if (!state.user) { openAuth('login'); return } state.ratingTab = 'short'; state.modal = 'ratingEdit' }
async function submitRating() { try { await request(`/animes/${state.selected.id}/rating`, { method: 'POST', body: JSON.stringify(state.rating) }); closeModal(); flash('评分/评论成功'); await loadCommentRecords(); await loadRecommendations(); await openDetail(state.selected.id); state.rating.comment = ''; state.rating.long_comment = '' } catch (e) { fail(e) } }
async function submitReply(commentId) { const content = (state.replyDrafts[commentId] || '').trim(); if (!content) return fail(new Error('请输入回复内容')); try { await request(`/comments/${commentId}/replies`, { method: 'POST', body: JSON.stringify({ content }) }); state.replyDrafts[commentId] = ''; state.openReplyBoxes[commentId] = true; flash('回复成功'); if (state.selected) await openDetail(state.selected.id) } catch (e) { fail(e) } }
async function deleteReply(replyId) { try { await request(`/comments/replies/${replyId}`, { method: 'DELETE' }); flash('回复已删除'); if (state.selected) await openDetail(state.selected.id) } catch (e) { fail(e) } }
async function toggleLikeComment(commentId, liked) { if (!state.user) { openAuth('login'); return } try { const method = liked ? 'DELETE' : 'POST'; const updated = await request(`/comments/${commentId}/upvote`, { method }); await refreshCommentInPlace(commentId, updated); flash(liked ? '已取消点赞' : '点赞成功') } catch (e) { fail(e) } }
async function toggleLikeReply(replyId, liked) { if (!state.user) { openAuth('login'); return } try { const method = liked ? 'DELETE' : 'POST'; const updated = await request(`/comments/replies/${replyId}/upvote`, { method }); await refreshReplyInPlace(replyId, updated); flash(liked ? '已取消点赞' : '点赞成功') } catch (e) { fail(e) } }
async function refreshCommentInPlace(commentId, updated) {
  if (!state.selected) return;
  const lists = ['short_comments', 'long_reviews'];
  for (const key of lists) {
    const arr = state.selected[key];
    if (!arr) continue;
    const idx = arr.findIndex(c => c.id === commentId);
    if (idx >= 0) { arr[idx] = { ...arr[idx], ...updated }; break; }
  }
}
async function refreshReplyInPlace(replyId, updated) {
  if (!state.selected) return;
  const lists = ['short_comments', 'long_reviews'];
  for (const key of lists) {
    const arr = state.selected[key];
    if (!arr) continue;
    for (const c of arr) {
      const ridx = c.replies?.findIndex(r => r.id === replyId);
      if (ridx >= 0) { c.replies[ridx] = { ...c.replies[ridx], ...updated }; return; }
    }
  }
}
async function updateWatch() { try { await request(`/watchlist/${state.selected.id}`, { method: 'PUT', body: JSON.stringify(state.watch) }); closeModal(); flash('追番进度已更新'); await loadWatchlist(); await openDetail(state.selected.id) } catch (e) { fail(e) } }
async function deleteWatch(animeId) { if (!confirm('确定要删除这部追番记录吗？')) return; try { await request(`/watchlist/${animeId}`, { method: 'DELETE' }); state.watchlist = state.watchlist.filter(x => x.anime.id !== animeId); flash('追番已删除') } catch (e) { fail(e) } }
async function loadWatchlist() { if (state.user) state.watchlist = (await request('/watchlist')).map(x => ({ ...x, anime: localizeAnime(x.anime) })) }
async function loadCommentRecords() { if (state.user) { const localRows = state.commentRecords.filter(x => String(x.id).startsWith('local-')); const serverRows = (await request('/me/comments')).map(x => ({ ...x, anime: localizeAnime(x.anime) })); state.commentRecords = [...localRows, ...serverRows] } }
async function deleteComment(id) { try { if (!String(id).startsWith('local-')) await request(`/me/comments/${id}`, { method: 'DELETE' }); state.commentRecords = state.commentRecords.filter(x => x.id !== id); if (state.selected) await openDetail(state.selected.id); flash('评论已删除') } catch (e) { fail(e) } }
async function loadRecommendations(refresh = false) { if (state.user) state.recommendations = (await request(`/recommendations${refresh ? '?refresh=true' : ''}`, { timeout: 8000 })).map(localizeAnime) }
async function refreshRecommendations() { if (!state.user || state.recommendationRefreshing) return; state.recommendationRefreshing = true; try { state.recommendations = (await request('/recommendations?refresh=true', { timeout: 8000 })).map(localizeAnime) } catch (e) { fail(e) } finally { state.recommendationRefreshing = false } }
async function drawBlindbox() { if (!state.user || state.blindboxLoading) return; state.blindboxLoading = true; try { const anime = await request('/blindbox', { timeout: 8000 }); state.blindboxResult = localizeAnime(anime); flash('盲盒抽取成功！') } catch (e) { fail(e) } finally { state.blindboxLoading = false } }
async function loadAdmin() { if (!isAdmin.value) return; state.dashboard = await request('/admin/dashboard'); state.settings = await request('/admin/settings'); state.logs = await request('/admin/audit-logs'); const res = await request('/animes?limit=200'); state.adminAnimes = res.items.map(localizeAnime); await loadUsers() }
async function loadUsers() { if (!isAdmin.value) return; state.adminUsers = await request('/admin/users') }
async function toggleUserActive(u) { try { await request(`/admin/users/${u.id}`, { method: 'PUT', body: JSON.stringify({ is_active: !u.is_active }) }); flash(u.is_active ? '已禁用账号' : '已启用账号'); await loadUsers(); await loadAdmin() } catch (e) { fail(e) } }
async function resetUserPassword(u) { const pw = state.userResetForm.password.trim(); if (!pw || pw.length < 6) { fail('密码至少6位'); return } try { await request(`/admin/users/${u.id}`, { method: 'PUT', body: JSON.stringify({ password: pw }) }); flash('密码已重置'); state.userResetForm = { id: null, password: '' } } catch (e) { fail(e) } }
async function saveSettings() { try { await request('/admin/settings', { method: 'PUT', body: JSON.stringify(state.settings) }); flash('参数已保存'); await loadAdmin() } catch (e) { fail(e) } }
async function createAnime() { try { const payload = { ...state.form, tags: state.form.tags.split(',').map(x => x.trim()).filter(Boolean) }; await request('/admin/animes', { method: 'POST', body: JSON.stringify(payload) }); flash('动漫已新增'); await loadAnimes(); await loadAdmin() } catch (e) { fail(e) } }
async function deleteAnime(id) { try { await request(`/admin/animes/${id}`, { method: 'DELETE' }); flash('删除成功'); await loadAnimes(); await loadAdmin() } catch (e) { fail(e) } }
async function importBangumi() { try { state.bangumi.result = '正在导入，请稍候...'; const payload = { keywords: state.bangumi.keywords.split(',').map(x => x.trim()).filter(Boolean), max_items: state.bangumi.max_items, page_size: state.bangumi.page_size, sleep_seconds: state.bangumi.sleep_seconds }; const result = await request('/admin/bangumi/import', { method: 'POST', body: JSON.stringify(payload), timeout: 180000 }); state.bangumi.result = `新增 ${result.created}，更新 ${result.updated}，跳过 ${result.skipped}，错误 ${result.errors.length}`; flash('Bangumi 导入完成'); await loadAnimes(); await loadAdmin() } catch (e) { fail(e); state.bangumi.result = '导入失败' } }
async function loadAll() { try { await loadMe(); await loadAnimes(1, true) } catch (e) { fail(e) } const jobs = []; if (state.user) jobs.push(loadRecommendations(true), loadWatchlist(), loadCommentRecords()); if (isAdmin.value) jobs.push(loadAdmin()); Promise.allSettled(jobs).then(rows => { const bad = rows.find(x => x.status === 'rejected'); if (bad) fail(bad.reason) }) }

function applyTheme(t) {
  const root = document.documentElement
  if (t === 'dark') root.setAttribute('data-theme', 'dark')
  else if (t === 'light') root.removeAttribute('data-theme')
  else window.matchMedia('(prefers-color-scheme: dark)').matches ? root.setAttribute('data-theme', 'dark') : root.removeAttribute('data-theme')
}
function toggleTheme() {
  const order = ['system', 'light', 'dark']
  state.theme = order[(order.indexOf(state.theme) + 1) % 3]
  localStorage.setItem('theme', state.theme)
  applyTheme(state.theme)
}
const themeLabel = computed(() => ({ system: '跟随系统', light: '浅色', dark: '深色' }[state.theme]))

onMounted(() => {
  refreshCaptcha('login'); refreshCaptcha('register'); loadAll()
  const saved = localStorage.getItem('theme') || 'system'
  state.theme = saved
  applyTheme(saved)
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { if (state.theme === 'system') applyTheme('system') })
  const closeMenuOutside = e => {
    if (userMenuRef.value && !userMenuRef.value.contains(e.target)) { state.userMenuOpen = false; state.notifOpen = false }
  }
  document.addEventListener('click', closeMenuOutside)
  document.addEventListener('touchstart', closeMenuOutside, { passive: true })
  setInterval(() => { fetch(`${API}/animes?limit=1`).catch(() => {}) }, 20000)
})
</script>
