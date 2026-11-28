const form = document.getElementById("login");
form.onsubmit = async event => {
  event.preventDefault();
  const button = form.querySelector("button");
  button.disabled = true;
  try {
    const response = await fetch("/api/login",{method:"POST",headers:{"Content-Type":"application/json","X-Trainer":"web"},body:JSON.stringify(Object.fromEntries(new FormData(form)))});
    const result = await response.json();
    if (!response.ok) throw Error(result.error);
    if (result.first) {
      document.getElementById("setup").hidden=false;
      form.elements.new.required=true;form.elements.new.focus();button.textContent="设置密码并登录";
    } else location.replace("/");
  } catch(error) {document.getElementById("error").textContent=error.message;}
  finally {button.disabled=false;}
};
