module.exports = {
  apps: [
    {
      name: 'prod-asistente-energia',
      namespace: 'asistente-energia',
      script: 'App.py',
      cwd: '/home/asistente-energia',

      // Recarga automática al cambiar archivos
      watch: true,
      ignore_watch: [
        "storage",       // tus datos persistentes
        "db",            // base de datos Milvus
        "static",        // si tienes archivos estáticos
        "static/docs/*", // si tienes archivos estáticos
        "logs",          // si generas logs en carpeta
        "node_modules",  // evita bucles infinitos
        ".git",
        "__pycache__"
      ],

      // Intérprete de Python
      interpreter: "python3",
      // interpreter: "/usr/local/bin/python3.10",

      // Manejo de fallos y logs
      autorestart: true,
      max_restarts: 10,
      restart_delay: 3000,
      error_file: "logs/err.log",
      out_file: "logs/out.log",
      merge_logs: true
    }
  ]
};
